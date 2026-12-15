/* Jadwal, browser version: the reading happens here, nothing is uploaded.
   The rules live in parse.js, ported line for line from app/parse.py. */
(function () {
  "use strict";

  var form = document.getElementById("form");
  var input = document.getElementById("file");
  var pick = document.getElementById("pick");
  var drop = document.getElementById("drop");
  var picked = document.getElementById("picked");
  var preview = document.getElementById("preview");
  var send = document.getElementById("send");
  var status = document.getElementById("status");
  var result = document.getElementById("result");
  var fields = document.getElementById("fields");
  var items = document.getElementById("items");
  var missing = document.getElementById("missing");
  var raw = document.getElementById("raw");
  var arabic = document.getElementById("arabic");
  var net = document.getElementById("net");
  var install = document.getElementById("install");

  var FIELDS = [
    ["vendor", "المورد", "vendor"],
    ["date", "التاريخ", "date"],
    ["currency", "العملة", "currency"],
    ["subtotal", "المجموع قبل الضريبة", "subtotal"],
    ["tax", "الضريبة", "tax"],
    ["total", "الإجمالي", "total"]
  ];

  var LABELS = {
    vendor: "المورد (vendor)",
    date: "التاريخ (date)",
    currency: "العملة (currency)",
    subtotal: "المجموع قبل الضريبة (subtotal)",
    tax: "الضريبة (tax)",
    total: "الإجمالي (total)",
    line_items: "البنود (line_items)"
  };

  var FIRST_RUN = "بنقرا الصورة على جهازك. أول مرة بينزّل محرك القراءة وحزمة اللغة (حوالي 11 ميجا) وبيتخزنوا على جهازك، وبعد كده الشغل كله من غير نت.";

  var current = null;
  var working = false;
  var workers = {};

  function say(text, kind) {
    if (!text) {
      status.hidden = true;
      status.className = "status";
      status.textContent = "";
      return;
    }
    status.hidden = false;
    status.className = "status " + (kind || "");
    status.textContent = text;
    if (kind === "working") {
      var bar = document.createElement("div");
      bar.className = "bar";
      bar.appendChild(document.createElement("span"));
      status.appendChild(bar);
    }
  }

  function setFile(file) {
    if (!file) return;
    if (!/^image\//.test(file.type)) {
      current = null;
      send.disabled = true;
      picked.textContent = "الملف ده مش صورة. جرّب صورة بصيغة JPG أو PNG أو WEBP.";
      preview.hidden = true;
      return;
    }
    current = file;
    picked.textContent = file.name + " (" + Math.round(file.size / 1024) + " كيلوبايت)";
    preview.src = URL.createObjectURL(file);
    preview.hidden = false;
    send.disabled = false;
    say("");
    result.hidden = true;
  }

  pick.addEventListener("click", function () { input.click(); });

  input.addEventListener("change", function () {
    setFile(input.files && input.files[0]);
  });

  ["dragenter", "dragover"].forEach(function (name) {
    drop.addEventListener(name, function (event) {
      event.preventDefault();
      drop.classList.add("over");
    });
  });

  ["dragleave", "dragend"].forEach(function (name) {
    drop.addEventListener(name, function () { drop.classList.remove("over"); });
  });

  drop.addEventListener("drop", function (event) {
    event.preventDefault();
    drop.classList.remove("over");
    var files = event.dataTransfer && event.dataTransfer.files;
    if (files && files.length) setFile(files[0]);
  });

  function number(value) {
    if (value === null || value === undefined) return null;
    return Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 });
  }

  function show(body) {
    fields.innerHTML = "";
    FIELDS.forEach(function (row) {
      var tr = document.createElement("tr");
      var label = document.createElement("th");
      label.textContent = row[1];
      var name = document.createElement("span");
      name.className = "field-name";
      name.textContent = row[2];
      label.appendChild(name);

      var value = document.createElement("td");
      value.className = "num";
      var rawValue = body[row[0]];
      if (rawValue === null || rawValue === undefined || rawValue === "") {
        value.textContent = "مش موجود على الصفحة";
        value.className = "num none";
      } else {
        value.textContent = row[0] === "subtotal" || row[0] === "tax" || row[0] === "total"
          ? number(rawValue)
          : rawValue;
      }

      tr.appendChild(label);
      tr.appendChild(value);
      fields.appendChild(tr);
    });

    items.innerHTML = "";
    var list = body.line_items || [];
    if (!list.length) {
      var tr = document.createElement("tr");
      var td = document.createElement("td");
      td.colSpan = 4;
      td.className = "none";
      td.textContent = "مفيش بنود اتقرأت من الصورة.";
      tr.appendChild(td);
      items.appendChild(tr);
    } else {
      list.forEach(function (item) {
        var row = document.createElement("tr");
        [item.description || "", number(item.quantity), number(item.unit_price), number(item.amount)]
          .forEach(function (cell, index) {
            var td = document.createElement("td");
            if (index > 0) td.className = "num";
            td.textContent = cell === null ? "—" : cell;
            row.appendChild(td);
          });
        items.appendChild(row);
      });
    }

    var unread = body.unread_fields || [];
    if (unread.length) {
      var names = unread.map(function (key) { return LABELS[key] || key; });
      missing.hidden = false;
      missing.textContent = "الحقول دي رجعت فاضية: " + names.join("، ") +
        ". يعنى القواعد ما لقتهاش على الصفحة، ومحطّيناش رقم من عندنا.";
    } else {
      missing.hidden = true;
      missing.textContent = "";
    }

    raw.textContent = body.ocr_text || "";
    result.hidden = false;
  }

  // Same preparation as app/ocr.py: grayscale, and double the pixels of a small crop.
  function toCanvas(file) {
    return createImageBitmap(file, { imageOrientation: "from-image" }).catch(function () {
      return new Promise(function (resolve, reject) {
        var img = new Image();
        img.onload = function () { resolve(img); };
        img.onerror = reject;
        img.src = URL.createObjectURL(file);
      });
    }).then(function (source) {
      var width = source.width;
      var height = source.height;
      var scale = width < 1000 ? 2 : 1;
      var canvas = document.createElement("canvas");
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
      var context = canvas.getContext("2d");
      context.filter = "grayscale(1)";
      context.imageSmoothingEnabled = true;
      context.imageSmoothingQuality = "high";
      context.drawImage(source, 0, 0, canvas.width, canvas.height);
      return canvas;
    });
  }

  function langOf() {
    return arabic && arabic.checked ? "ara+eng" : "eng";
  }

  function engine(langs, onProgress) {
    if (workers[langs]) return workers[langs];
    var worker = Tesseract.createWorker(langs, 1, {
      workerPath: "vendor/worker.min.js",
      corePath: "vendor/",
      langPath: "vendor",
      workerBlobURL: false,
      gzip: true,
      logger: function (message) {
        if (message && typeof message.progress === "number") onProgress(message);
      }
    });
    workers[langs] = worker;
    worker.catch(function () { delete workers[langs]; });
    return worker;
  }

  var STEPS = {
    "loading tesseract core": "بنحمّل محرك القراءة",
    "initializing tesseract": "بنشغّل محرك القراءة",
    "loading language traineddata": "بنحمّل حزمة اللغة",
    "initializing api": "بنجهز القارئ",
    "recognizing text": "بنقرا الصورة"
  };

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!current || working) return;

    working = true;
    send.disabled = true;
    send.textContent = "بيقرا…";
    result.hidden = true;
    say(FIRST_RUN, "working");

    var langs = langOf();
    var started = Date.now();

    toCanvas(current)
      .then(function (canvas) {
        return engine(langs, function (message) {
          if (working) {
            var step = STEPS[message.status] || "بنقرا الصورة";
            var percent = Math.round((message.progress || 0) * 100);
            say(step + "… " + percent + "%", "working");
          }
        }).then(function (worker) {
          return worker.recognize(canvas);
        });
      })
      .then(function (out) {
        var text = (out && out.data && out.data.text) || "";
        if (!text.trim()) {
          var empty = new Error("NO_TEXT");
          empty.code = "NO_TEXT";
          throw empty;
        }
        var invoice = JadwalParse.parseInvoice(text);
        say("خلصنا في " + Math.round((Date.now() - started) / 1000) + " ثانية. النتيجة تحت.", "");
        show(invoice);
      })
      .catch(function (error) {
        var text;
        if (error && error.code === "NO_TEXT") {
          text = "مفيش نص ظاهر في الصورة. جرّب تصوّر الورقة تاني في نور أحسن، وخليها تملأ الكادر.";
        } else if (error && /image/i.test(String(error.name || "") + String(error.message || ""))) {
          text = "الخدمة مش عارفة تفتح الصورة دي. جرّب صورة JPG أو PNG أو WEBP، ولو الملف تقيل ابعته تاني بعد ما تصغّره.";
        } else {
          text = "حصلت مشكلة في القراءة على الجهاز: " + (error && error.message ? error.message : "خطأ مش معروف") +
            ". جرّب تحديث الصفحة، ولو كررت نفس الحكاية ابعت لنا الصورة على الواتساب.";
        }
        say(text, "error");
        if (workers[langs]) {
          workers[langs].then(function (worker) { worker.terminate(); }).catch(function () {});
          delete workers[langs];
        }
      })
      .then(function () {
        working = false;
        send.disabled = false;
        send.textContent = "اقرأ الفاتورة";
      });
  });

  // Network state, so the page says plainly whether it is running from the device.
  function paintNet() {
    if (!net) return;
    if (navigator.onLine) {
      net.textContent = "النت شغال. القراءة بتحصل على جهازك برضه، مفيش صورة بتترفع لأي مكان.";
      net.className = "net";
    } else {
      net.textContent = "النت مقفول، والصفحة شغالة من جهازك.";
      net.className = "net off";
    }
  }
  window.addEventListener("online", paintNet);
  window.addEventListener("offline", paintNet);
  paintNet();

  // Install prompt, when the browser offers one.
  var prompt = null;
  window.addEventListener("beforeinstallprompt", function (event) {
    event.preventDefault();
    prompt = event;
    if (install) install.hidden = false;
  });
  if (install) {
    install.addEventListener("click", function () {
      if (!prompt) return;
      prompt.prompt();
      prompt = null;
      install.hidden = true;
    });
  }

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").then(function (registration) {
      return navigator.serviceWorker.ready.then(function () { return registration; });
    }).catch(function () {
      /* first visit offline, or a browser without service workers: the page still works online */
    });
    navigator.serviceWorker.addEventListener("message", function (event) {
      var data = event.data || {};
      if (data.type === "precache" && data.done < data.total) {
        if (!working) {
          var percent = Math.round((data.done / data.total) * 100);
          say("بنخزّن ملفات القراءة على جهازك علشان تشتغل من غير نت… " + percent + "%", "working");
        }
      }
      if (data.type === "precache" && data.done === data.total && !working) {
        say("");
      }
    });
  }
})();

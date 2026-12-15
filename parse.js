/* The rules that turn invoice text into fields, ported line for line from app/parse.py.
   Same constants, same order, same output shape. Plain string work, no model. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.JadwalParse = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // A line with one of these words is a label or a header, not a company name.
  var NOT_A_VENDOR = [
    "invoice", "receipt", "tax invoice", "statement", "bill to",
    "فاتورة", "إيصال", "ايصال"
  ];

  var DATE_LABELS = ["invoice date", "date", "issued", "التاريخ", "تاريخ"];
  var SUBTOTAL_LABELS = ["subtotal", "sub total", "net total", "المجموع الفرعي", "قبل الضريبة"];
  var TAX_LABELS = ["vat", "tax", "ضريبة", "ض.ق.م"];
  // a registration number is not a tax amount
  var TAX_NOT_AMOUNT = ["tax id", "vat no", "vat reg", "tax no", "tax reg", "رقم ضريبي"];
  var TOTAL_LABELS = ["grand total", "total due", "amount due", "total", "المجموع الكلي", "الإجمالي", "الاجمالي"];

  var CURRENCY_CODES = ["EGP", "USD", "EUR", "GBP", "SAR", "AED", "QAR", "KWD"];
  var CURRENCY_SYMBOLS = [["$", "USD"], ["€", "EUR"], ["£", "GBP"], ["ج.م", "EGP"], ["ر.س", "SAR"]];

  var MONTHS = {
    jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6,
    jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12
  };

  var WORD = /[A-Za-z\u0600-\u06FF]/;
  var WORD2 = /[A-Za-z\u0600-\u06FF]{2,}/;

  function escapeRe(text) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function hasAny(haystack, needles) {
    for (var i = 0; i < needles.length; i++) {
      if (haystack.indexOf(needles[i]) !== -1) return true;
    }
    return false;
  }

  // A number, with an optional thousands separator and an optional decimal part.
  function numberMatches(line) {
    var pattern = /-?(?:\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)/g;
    var out = [];
    var match;
    while ((match = pattern.exec(line)) !== null) {
      out.push(match[0]);
      if (match.index === pattern.lastIndex) pattern.lastIndex++;
    }
    return out;
  }

  // invoices write 1,368.00 and 1.368,00 and 45,50, so both separators are handled
  function toNumber(raw) {
    var text = raw.split(" ").join("").split("\u00a0").join("");
    if (text.indexOf(",") !== -1 && text.indexOf(".") !== -1) {
      // the last separator is the decimal one
      if (text.lastIndexOf(",") > text.lastIndexOf(".")) {
        text = text.split(".").join("").split(",").join(".");
      } else {
        text = text.split(",").join("");
      }
    } else if (text.indexOf(",") !== -1) {
      var cut = text.lastIndexOf(",");
      var tail = text.slice(cut + 1);
      // "1,368" is one thousand, "45,50" is forty five and a half
      text = tail.length === 2 ? text.split(",").join(".") : text.split(",").join("");
    }
    if (!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(text)) return null;
    var value = Number(text);
    return isFinite(value) ? value : null;
  }

  function amounts(line) {
    var out = [];
    var raw = numberMatches(line);
    for (var i = 0; i < raw.length; i++) {
      var value = toNumber(raw[i]);
      if (value !== null) out.push(value);
    }
    return out;
  }

  function iso(year, month, day) {
    if (!(month >= 1 && month <= 12 && day >= 1 && day <= 31 && year >= 1990 && year <= 2100)) return null;
    if (month === 2 && day > 29) return null;
    if ((month === 4 || month === 6 || month === 9 || month === 11) && day > 30) return null;
    return (
      String(year).padStart(4, "0") + "-" +
      String(month).padStart(2, "0") + "-" +
      String(day).padStart(2, "0")
    );
  }

  function dateOn(line) {
    var match = line.match(/\b(\d{4})-(\d{2})-(\d{2})\b/);
    if (match) return iso(+match[1], +match[2], +match[3]);

    match = line.match(/\b(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})\b/);
    if (match) {
      // day first: 04/11/2026 is 4 November, which is how invoices here are written
      return iso(+match[3], +match[2], +match[1]);
    }

    match = line.match(/\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b/);
    if (match && MONTHS[match[2].slice(0, 3).toLowerCase()]) {
      return iso(+match[3], MONTHS[match[2].slice(0, 3).toLowerCase()], +match[1]);
    }

    match = line.match(/\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b/);
    if (match && MONTHS[match[1].slice(0, 3).toLowerCase()]) {
      return iso(+match[3], MONTHS[match[1].slice(0, 3).toLowerCase()], +match[2]);
    }

    return null;
  }

  // The first line that is not a header word, a total or a line item.
  function vendor(lines) {
    var labels = DATE_LABELS.concat(SUBTOTAL_LABELS, TAX_LABELS, TOTAL_LABELS);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (!WORD.test(line)) continue;
      if (line.indexOf(":") !== -1) continue;
      if (hasAny(line.toLowerCase(), labels)) continue;
      if (amounts(line).length >= 3) continue;

      // two columns sometimes land on one line, as in "NILE TEXTILES INVOICE"
      var name = line;
      for (var w = 0; w < NOT_A_VENDOR.length; w++) {
        name = name.replace(new RegExp("\\s*" + escapeRe(NOT_A_VENDOR[w]) + "\\s*$", "i"), "");
      }
      if (hasAny(name.toLowerCase(), NOT_A_VENDOR)) continue;
      name = name.trim().split(/\s+/).join(" ").replace(/^[ .,\-|]+/, "").replace(/[ .,\-|]+$/, "");
      if (WORD2.test(name)) return name;
    }
    return null;
  }

  // The first date on the page, preferring a line that is labelled as the invoice date.
  function date(lines) {
    var i;
    for (i = 0; i < lines.length; i++) {
      if (hasAny(lines[i].toLowerCase(), DATE_LABELS)) {
        var found = dateOn(lines[i]);
        if (found) return found;
      }
    }
    for (i = 0; i < lines.length; i++) {
      var any = dateOn(lines[i]);
      if (any) return any;
    }
    return null;
  }

  function currency(text) {
    for (var i = 0; i < CURRENCY_CODES.length; i++) {
      var code = CURRENCY_CODES[i];
      if (new RegExp("\\b" + code + "\\b", "i").test(text)) return code;
    }
    for (var s = 0; s < CURRENCY_SYMBOLS.length; s++) {
      if (text.indexOf(CURRENCY_SYMBOLS[s][0]) !== -1) return CURRENCY_SYMBOLS[s][1];
    }
    return null;
  }

  // The last number on the last line that carries one of these labels, or on the line under it.
  function labelledAmount(lines, labels, skip) {
    skip = skip || [];
    for (var index = lines.length - 1; index >= 0; index--) {
      var low = lines[index].toLowerCase();
      if (hasAny(low, skip)) continue;
      if (!hasAny(low, labels)) continue;
      var found = amounts(lines[index]);
      if (found.length) return found[found.length - 1];
      // some invoices put the label on one line and the amount under it
      if (index + 1 < lines.length) {
        var below = amounts(lines[index + 1]);
        if (below.length === 1) return below[0];
      }
      return null;
    }
    return null;
  }

  // description, then quantity, unit price and amount
  function lineItems(lines) {
    var items = [];
    var skip = NOT_A_VENDOR.concat(SUBTOTAL_LABELS, TAX_LABELS, TOTAL_LABELS);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (hasAny(line.toLowerCase(), skip)) continue;
      if (dateOn(line)) continue;
      var raw = numberMatches(line);
      if (raw.length < 3) continue;

      var starts = startsOf(line, raw);
      if (!starts) continue;
      var description = line.slice(0, starts[starts.length - 3]).replace(/^[ .:\-|*\t]+/, "").replace(/[ .:\-|*\t]+$/, "");
      description = description.replace(/^\d{1,3}\s+/, "");
      description = description.trim().split(/\s+/).join(" ");
      if (!WORD.test(description)) continue;

      var quantity = toNumber(raw[raw.length - 3]);
      var unitPrice = toNumber(raw[raw.length - 2]);
      var amount = toNumber(raw[raw.length - 1]);
      if (quantity === null || unitPrice === null || amount === null) continue;
      if (Math.min(quantity, unitPrice, amount) <= 0) {
        // a row of a real invoice has a positive quantity and a positive amount
        continue;
      }
      items.push({
        description: description,
        quantity: quantity,
        unit_price: unitPrice,
        amount: amount
      });
    }
    return items;
  }

  function startsOf(line, raw) {
    var pattern = /-?(?:\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)/g;
    var starts = [];
    var match;
    while ((match = pattern.exec(line)) !== null) {
      starts.push(match.index);
      if (match.index === pattern.lastIndex) pattern.lastIndex++;
    }
    return starts.length === raw.length ? starts : null;
  }

  function parseInvoice(text) {
    var lines = String(text == null ? "" : text)
      .split(/\r\n|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]/)
      .map(function (line) { return line.trim(); })
      .filter(function (line) { return line.length > 0; });

    var invoice = {
      vendor: vendor(lines),
      date: date(lines),
      currency: currency(text == null ? "" : String(text)),
      subtotal: labelledAmount(lines, SUBTOTAL_LABELS),
      tax: labelledAmount(lines, TAX_LABELS, TAX_NOT_AMOUNT),
      total: labelledAmount(lines, TOTAL_LABELS, SUBTOTAL_LABELS),
      line_items: lineItems(lines),
      unread_fields: [],
      ocr_text: text == null ? "" : String(text)
    };

    var wanted = ["vendor", "date", "currency", "subtotal", "tax", "total"];
    for (var i = 0; i < wanted.length; i++) {
      if (invoice[wanted[i]] === null) invoice.unread_fields.push(wanted[i]);
    }
    if (!invoice.line_items.length) invoice.unread_fields.push("line_items");
    return invoice;
  }

  return {
    parseInvoice: parseInvoice,
    // exposed for the parity test only
    _toNumber: toNumber,
    _dateOn: dateOn,
    _vendor: vendor,
    _lineItems: lineItems
  };
});

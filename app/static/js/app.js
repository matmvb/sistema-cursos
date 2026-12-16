/* Interações mínimas: menu móvel, copiar e confirmação. */
(function () {
  "use strict";

  var body = document.body;
  var toggle = document.querySelector("[data-nav-toggle]");
  var overlay = document.querySelector("[data-nav-close]");

  function setNav(open) {
    body.classList.toggle("nav-open", open);
    if (overlay) {
      overlay.hidden = !open;
    }
    if (toggle) {
      toggle.setAttribute("aria-expanded", String(open));
    }
  }

  if (toggle) {
    toggle.addEventListener("click", function () {
      setNav(!body.classList.contains("nav-open"));
    });
  }

  if (overlay) {
    overlay.addEventListener("click", function () {
      setNav(false);
    });
  }

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      setNav(false);
    }
  });

  var desktop = window.matchMedia("(min-width: 1061px)");
  if (desktop.addEventListener) {
    desktop.addEventListener("change", function (event) {
      if (event.matches) {
        setNav(false);
      }
    });
  }

  });

  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var text = button.getAttribute("data-copy") || "";
      var done = function () {
        var original = button.innerHTML;
        button.textContent = "Copiado";
        window.setTimeout(function () {
          button.innerHTML = original;
        }, 1600);
      };

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () {
          fallbackCopy(text, done);
        });
      } else {
        fallbackCopy(text, done);
      }
    });
  });

  function fallbackCopy(text, done) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand("copy");
      done();
    } catch (error) {
      /* sem suporte a cópia: mantém o endereço visível na tela */
    }
    area.remove();
  }

  document.querySelectorAll("[data-dismiss-alert]").forEach(function (button) {
    button.addEventListener("click", function () {
      var alert = button.closest(".alert");
      if (alert) {
        alert.remove();
      }
    });
  });

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var message = form.getAttribute("data-confirm");
      if (message && !window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  document.querySelectorAll("nav a.nav-link").forEach(function (link) {
    link.addEventListener("click", function () {
      if (window.matchMedia("(max-width: 1060px)").matches) {
        setNav(false);
      }
    });
  });

  function digitsOnly(value) {
    return (value || "").replace(/\D/g, "");
  }

  function maskCpf(value) {
    var digits = digitsOnly(value).slice(0, 11);
    if (digits.length <= 3) return digits;
    if (digits.length <= 6) return digits.slice(0, 3) + "." + digits.slice(3);
    if (digits.length <= 9) {
      return digits.slice(0, 3) + "." + digits.slice(3, 6) + "." + digits.slice(6);
    }
    return (
      digits.slice(0, 3) + "." + digits.slice(3, 6) + "." +
      digits.slice(6, 9) + "-" + digits.slice(9)
    );
  }

  function maskPhone(value) {
    var digits = digitsOnly(value).slice(0, 11);
    if (digits.length <= 2) return digits;
    if (digits.length <= 6) {
      return "(" + digits.slice(0, 2) + ") " + digits.slice(2);
    }
    if (digits.length <= 10) {
      return (
        "(" + digits.slice(0, 2) + ") " + digits.slice(2, 6) + "-" +
        digits.slice(6)
      );
    }
    return (
      "(" + digits.slice(0, 2) + ") " + digits.slice(2, 7) + "-" +
      digits.slice(7)
    );
  }

  function maskCep(value) {
    var digits = digitsOnly(value).slice(0, 8);
    if (digits.length <= 5) return digits;
    return digits.slice(0, 5) + "-" + digits.slice(5);
  }

  document.querySelectorAll("[data-mask]").forEach(function (input) {
    var type = input.getAttribute("data-mask");
    if (type === "money") {
      input.addEventListener("blur", function () {
        var raw = (input.value || "").replace(/[^\d,.-]/g, "").trim();
        if (!raw) return;
        var integer;
        var decimals;
        if (raw.indexOf(",") !== -1) {
          var parts = raw.split(",");
          integer = (parts[0] || "0").replace(/\D/g, "") || "0";
          decimals = (parts[1] || "").replace(/\D/g, "").slice(0, 2);
        } else if (/^\d+\.\d{1,2}$/.test(raw)) {
          var dotParts = raw.split(".");
          integer = dotParts[0] || "0";
          decimals = dotParts[1].slice(0, 2);
        } else {
          integer = raw.replace(/\./g, "") || "0";
          decimals = "";
        }
        while (decimals.length < 2) decimals += "0";
        input.value = integer + "," + decimals;
      });
      return;
    }
    input.addEventListener("input", function () {
      if (type === "cpf") input.value = maskCpf(input.value);
      if (type === "phone") input.value = maskPhone(input.value);
      if (type === "cep") input.value = maskCep(input.value);
    });
  });

  document.querySelectorAll("[data-uppercase]").forEach(function (input) {
    input.addEventListener("input", function () {
      input.value = input.value.toUpperCase();
    });
  });

  document.querySelectorAll("[data-auto-submit]").forEach(function (select) {
    select.addEventListener("change", function () {
      if (select.form) {
        if (select.form.requestSubmit) {
          select.form.requestSubmit();
        } else {
          select.form.submit();
        }
      }
    });
  });

  document.querySelectorAll("[data-financial-select]").forEach(function (select) {
    var form = select.form;
    if (!form) return;

    function checkFinancial() {
      if (!select.value) return;
      var box = form.querySelector(
        'input[name="guardian_ids"][value="' + select.value + '"]'
      );
      if (box && !box.checked) {
        box.checked = true;
      }
    }

    select.addEventListener("change", checkFinancial);

    form.querySelectorAll('input[name="guardian_ids"]').forEach(function (box) {
      box.addEventListener("change", function () {
        if (!box.checked && select.value === box.value) {
          select.value = "";
        }
      });
    });

    form.addEventListener("submit", checkFinancial);
  });

  // --- Matrículas -----------------------------------------------------------

  function parseCents(value) {
    var raw = (value || "").replace(/[^\d,.-]/g, "").trim();
    if (!raw) return 0;
    if (raw.indexOf(",") !== -1) {
      raw = raw.replace(/\./g, "").replace(",", ".");
    } else if (!/^\d+\.\d{1,2}$/.test(raw)) {
      raw = raw.replace(/\./g, "");
    }
    var number = parseFloat(raw);
    return isNaN(number) ? 0 : Math.round(number * 100);
  }

  function parseBasisPoints(value) {
    var raw = (value || "").replace(/[^\d,.-]/g, "").trim();
    if (!raw) return 0;
    raw = raw.replace(",", ".");
    var number = parseFloat(raw);
    return isNaN(number) ? 0 : Math.round(number * 100);
  }

  var currency = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL"
  });

  function formatInputCents(cents) {
    return (cents / 100).toFixed(2).replace(".", ",");
  }

  document.querySelectorAll("[data-enrollment-preview]").forEach(function (form) {
    var contracted = form.querySelector("[data-contracted]");
    var discountType = form.querySelector('select[name="discount_type"]');
    var discountValue = form.querySelector("[data-discount-value]");
    var previewContracted = form.querySelector("[data-preview-contracted]");
    var previewDiscount = form.querySelector("[data-preview-discount]");
    var previewFinal = form.querySelector("[data-preview-final]");
    var courseSelect = form.querySelector('select[name="course_id"]');
    var classSelect = form.querySelector('select[name="class_id"]');

    function updatePreview() {
      if (!contracted) return;
      var contractedCents = parseCents(contracted.value);
      var discountCents = 0;
      if (discountType && discountType.value === "percent") {
        var bp = Math.min(10000, Math.max(0, parseBasisPoints(discountValue ? discountValue.value : "")));
        discountCents = Math.round((contractedCents * bp) / 10000);
      } else {
        discountCents = Math.max(0, parseCents(discountValue ? discountValue.value : ""));
      }
      var finalCents = contractedCents - discountCents;
      if (previewContracted) previewContracted.textContent = currency.format(contractedCents / 100);
      if (previewDiscount) previewDiscount.textContent = currency.format(discountCents / 100);
      if (previewFinal) {
        previewFinal.textContent = currency.format(finalCents / 100);
        previewFinal.classList.toggle("is-negative", finalCents < 0);
      }
    }

    if (contracted) contracted.addEventListener("input", updatePreview);
    if (discountType) discountType.addEventListener("change", updatePreview);
    if (discountValue) discountValue.addEventListener("input", updatePreview);

    if (courseSelect && classSelect) {
      var classOptions = Array.prototype.slice.call(classSelect.options);

      function filterClasses() {
        var course = courseSelect.value;
        classOptions.forEach(function (option) {
          if (!option.value) return;
          var visible = Boolean(course) && option.getAttribute("data-course") === course;
          option.hidden = !visible;
          option.disabled = !visible;
        });
        var selected = classSelect.options[classSelect.selectedIndex];
        if (selected && selected.disabled) {
          classSelect.value = "";
        }
      }

      function fillCoursePrice() {
        var option = courseSelect.options[courseSelect.selectedIndex];
        var price = option ? option.getAttribute("data-price") : null;
        if (price && contracted && !contracted.value.trim()) {
          contracted.value = formatInputCents(parseInt(price, 10));
          updatePreview();
        }
      }

      courseSelect.addEventListener("change", function () {
        classSelect.value = "";
        filterClasses();
        fillCoursePrice();
      });
      filterClasses();
      fillCoursePrice();
    }

    updatePreview();
  });

  document.querySelectorAll("[data-status-form]").forEach(function (form) {
    var select = form.querySelector('select[name="status"]');
    var justification = form.querySelector("[data-status-justification]");
    var hint = form.querySelector("[data-status-hint]");
    if (!select) return;

    function updateRequired() {
      var required = select.value === "suspended" || select.value === "cancelled";
      if (justification) {
        justification.required = required;
      }
      if (hint) {
        hint.textContent = required
          ? "Obrigatória para suspender ou cancelar."
          : "Opcional para as demais situações.";
      }
    }

    select.addEventListener("change", updateRequired);
    updateRequired();
  });

  document.querySelectorAll("[data-attendance-all]").forEach(function (button) {
    button.addEventListener("click", function () {
      var value = button.getAttribute("data-attendance-all");
      var form = button.closest("form");
      if (!form) return;
      form.querySelectorAll('select[name="statuses"]').forEach(function (select) {
        select.value = value;
      });
    });
  });

  document.querySelectorAll("[data-restore-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("button[type=submit]");
      if (!button) return;
      button.disabled = true;
      button.textContent = "Restaurando dados...";
    });
  });

  document.querySelectorAll("[data-report-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("[data-report-submit]");
      if (!button) return;
      button.disabled = true;
      button.textContent = "Gerando relatório...";
    });
  });

  document.querySelectorAll("[data-select-all]").forEach(function (master) {
    var form = master.closest("form");
    if (!form) return;
    var boxes = Array.prototype.slice.call(
      form.querySelectorAll("[data-enrollment-checkbox]")
    );

    function refreshMaster() {
      var checked = boxes.filter(function (box) { return box.checked; }).length;
      master.checked = boxes.length > 0 && checked === boxes.length;
      master.indeterminate = checked > 0 && checked < boxes.length;
    }

    master.addEventListener("change", function () {
      boxes.forEach(function (box) { box.checked = master.checked; });
      refreshMaster();
    });
    boxes.forEach(function (box) {
      box.addEventListener("change", refreshMaster);
    });
    refreshMaster();
  });
})();

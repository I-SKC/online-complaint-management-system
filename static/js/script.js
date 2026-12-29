/* ==========================================================================
   OCMS - client-side helpers (vanilla JavaScript)
   The server validates everything again; these checks only give fast feedback.
   ========================================================================== */
(function () {
  "use strict";

  /* ---------------------------------------------------------------------
     1. Bootstrap-style client validation for forms with [data-validate]
     --------------------------------------------------------------------- */
  function validateForm(form) {
    var valid = true;

    // Check built-in HTML constraints (required, minlength, pattern, ...).
    var fields = form.querySelectorAll("input, select, textarea");
    fields.forEach(function (field) {
      if (field.disabled || field.type === "hidden" || field.type === "submit") {
        return;
      }
      if (!field.checkValidity()) {
        field.classList.add("is-invalid");
        valid = false;
      } else {
        field.classList.remove("is-invalid");
      }
    });

    // Check that new password and confirmation match.
    form.querySelectorAll("[data-confirm-for]").forEach(function (confirmInput) {
      var passwordField = form.querySelector(
        '[name="' + confirmInput.getAttribute("data-confirm-for") + '"]'
      );
      var message = confirmInput.parentElement.querySelector("[data-password-mismatch]");
      if (!passwordField || !message) {
        return;
      }
      if (confirmInput.value !== passwordField.value) {
        confirmInput.classList.add("is-invalid");
        message.classList.add("d-block");
        valid = false;
      } else {
        confirmInput.classList.remove("is-invalid");
        message.classList.remove("d-block");
      }
    });

    return valid;
  }

  document.querySelectorAll("form[data-validate]").forEach(function (form) {
    form.setAttribute("novalidate", "novalidate");
    form.addEventListener("submit", function (event) {
      if (!validateForm(form)) {
        event.preventDefault();
        event.stopPropagation();
        var firstInvalid = form.querySelector(".is-invalid");
        if (firstInvalid && typeof firstInvalid.focus === "function") {
          firstInvalid.focus();
        }
      }
    });

    // Remove the error style as soon as the user fixes a field.
    form.querySelectorAll("input, select, textarea").forEach(function (field) {
      field.addEventListener("input", function () {
        if (field.checkValidity()) {
          field.classList.remove("is-invalid");
        }
      });
    });
  });

  /* ---------------------------------------------------------------------
     2. Character counters: <textarea data-counter="description">
        with <span data-counter-for="description">
     --------------------------------------------------------------------- */
  document.querySelectorAll("[data-counter]").forEach(function (field) {
    var name = field.getAttribute("data-counter");
    var output = document.querySelector('[data-counter-for="' + name + '"]');
    if (!output) {
      return;
    }
    function update() {
      output.textContent = String(field.value.length);
    }
    field.addEventListener("input", update);
    update();
  });

  /* ---------------------------------------------------------------------
     3. Uppercase inputs: <input data-uppercase> (reference numbers)
     --------------------------------------------------------------------- */
  document.querySelectorAll("[data-uppercase]").forEach(function (field) {
    field.addEventListener("input", function () {
      var start = field.selectionStart;
      field.value = field.value.toUpperCase();
      if (typeof start === "number") {
        field.setSelectionRange(start, start);
      }
    });
  });

  /* ---------------------------------------------------------------------
     4. Auto-dismiss flash messages after 7 seconds
     --------------------------------------------------------------------- */
  document.querySelectorAll(".flash-alert").forEach(function (alert) {
    window.setTimeout(function () {
      if (window.bootstrap && bootstrap.Alert) {
        var instance = bootstrap.Alert.getOrCreateInstance(alert);
        instance.close();
      }
    }, 7000);
  });
})();

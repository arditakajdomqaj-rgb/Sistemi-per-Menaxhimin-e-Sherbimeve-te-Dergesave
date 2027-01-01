/*
 * shipment_form.js - Forma e dergeses (krijim dhe ndryshim).
 *
 * Validimi behet ne browser dhe ne backend.
 */

const ShipmentForm = (function () {

  const FIELDS = [
    "sender_name", "sender_phone", "pickup_address",
    "receiver_name", "receiver_phone", "delivery_address",
    "city", "weight_kg", "price",
  ];

  // KERKESA 9 - Kontrollon numrin real te shifrave
  function validPhone(value) {
    if (value.length > 20) return false;

    if (!/^\+?[0-9 ]+$/.test(value)) return false;

    const digits = value.replace(/[^0-9]/g, "");

    return digits.length >= 8 && digits.length <= 15;
  }

  const modalEl = document.getElementById("shipment-modal");

  const form = document.getElementById("shipment-form");

  const title = document.getElementById("shipment-modal-title");

  const saveBtn = document.getElementById("shipment-save");

  const errorBox = document.getElementById("shipment-form-error");

  const modal = new bootstrap.Modal(modalEl);

  let editing = null;
  let onSaved = null;

  function readForm() {

    const data = {};

    FIELDS.forEach((f) => {
      data[f] = form.elements[f].value.trim();
    });

    return data;
  }

  function validate(data) {

    const errors = {};

    FIELDS.forEach((f) => {
      if (!data[f]) {
        errors[f] = "This field is required.";
      }
    });

    // Validimi i telefonit te derguesit dhe marresit
    ["sender_phone", "receiver_phone"].forEach((f) => {

      if (data[f] && !validPhone(data[f])) {
        errors[f] =
          "Enter a valid phone number (8-15 digits, e.g. +383 44 123 456).";
      }
    });

    // Pesha minimale sipas kufizimit ne databaze
    if (
      data.weight_kg &&
      !(Number(data.weight_kg) >= 0.01)
    ) {
      errors.weight_kg = "Weight must be at least 0.01 kg.";
    }

    // Cmimi nuk mund te jete negativ
    if (
      data.price &&
      !(Number(data.price) >= 0)
    ) {
      errors.price = "Price cannot be negative.";
    }

    return errors;
  }

  form.addEventListener("submit", async (event) => {

    event.preventDefault();

    UI.clearFieldErrors(form);
    errorBox.classList.add("d-none");

    const data = readForm();
    const errors = validate(data);

    if (Object.keys(errors).length) {

      Object.entries(errors).forEach(([f, msg]) =>
        UI.setFieldError(form, f, msg)
      );

      form.querySelector(".is-invalid").focus();
      return;
    }

    UI.busy(saveBtn, true);

    try {

      const saved = editing
        ? await Api.updateShipment(editing.id, data)
        : await Api.createShipment(data);

      modal.hide();

      if (onSaved) {
        onSaved(saved, !editing);
      }

    } catch (err) {

      // Shfaq gabimet e validimit nga backend-i
      if (!UI.showServerErrors(form, err.details)) {

        errorBox.textContent = err.message;
        errorBox.classList.remove("d-none");

      }

    } finally {

      UI.busy(saveBtn, false);

    }
  });

  return {

    open({ shipment = null, saved = null } = {}) {

      editing = shipment;
      onSaved = saved;

      form.reset();
      UI.clearFieldErrors(form);
      errorBox.classList.add("d-none");

      title.textContent = shipment
        ? `Edit shipment ${shipment.tracking_code}`
        : "New shipment";

      saveBtn.textContent = shipment
        ? "Save changes"
        : "Create shipment";

      if (shipment) {

        FIELDS.forEach((f) => {
          form.elements[f].value = shipment[f] ?? "";
        });

      }

      modal.show();

      setTimeout(
        () => form.elements.sender_name.focus(),
        300
      );
    },

  };

})();
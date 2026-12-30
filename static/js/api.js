/*
 * api.js - Komunikimi me backend-in.
 * Autentikimi, CSRF, faqezimi dhe trajtimi i gabimeve.
 */

const ERROR_MESSAGES = {
  NETWORK_ERROR: "Cannot reach the server. Check your connection and try again.",
  INVALID_CREDENTIALS: "Incorrect username or password.",
  TOO_MANY_ATTEMPTS: "Too many requests. Please wait a minute and try again.",
  NOT_AUTHENTICATED: "Your session has expired. Please sign in again.",
  PERMISSION_DENIED: "You don't have permission to perform this action.",
  NOT_FOUND: "The requested item was not found.",
  SHIPMENT_NOT_FOUND: "No shipment found with this tracking code.",
  VALIDATION_ERROR: "Some fields are invalid. Please check the form.",
  INVALID_STATUS_TRANSITION: "This status change is not allowed from the current status.",
  INVALID_STATUS: "This status is not valid for this action.",
  NOTE_REQUIRED: "Please provide a reason for the failed delivery.",
  INVALID_COURIER: "The selected courier does not exist or is inactive.",
  INVALID_FILTER: "One of the filters has an invalid value.",
  SHIPMENT_LOCKED: "This shipment can no longer be edited because it has been picked up.",
  CANNOT_CANCEL: "Delivered or cancelled shipments cannot be cancelled.",
  COURIER_HAS_ACTIVE_SHIPMENTS: "This courier has active shipments. Reassign or complete them before deactivation.",
};


class ApiError extends Error {

  constructor(code, message, status, details) {

    super(message);

    this.code = code;
    this.status = status;
    this.details = details;

  }
}


const Api = {

  BASE: "/api",

  getCSRFToken() {

    const cookie = document.cookie
      .split(";")
      .map(value => value.trim())
      .find(value => value.startsWith("csrftoken="));

    return cookie
      ? decodeURIComponent(cookie.substring("csrftoken=".length))
      : "";
  },

  async request(path, { method = "GET", body = null, auth = true } = {}) {

    const headers = {
      Accept: "application/json"
    };

    if (body !== null) {
      headers["Content-Type"] = "application/json";
    }

    if (!["GET", "HEAD", "OPTIONS"].includes(method.toUpperCase())) {

      headers["X-CSRFToken"] = this.getCSRFToken();

    }

    let response;

    try {

      response = await fetch(this.BASE + path, {

        method,
        headers,
        credentials: "same-origin",

        body: body !== null
          ? JSON.stringify(body)
          : null,

      });

    } catch (networkError) {

      throw new ApiError(
        "NETWORK_ERROR",
        ERROR_MESSAGES.NETWORK_ERROR,
        0
      );

    }

    const data = await response.json().catch(() => null);

    if (!response.ok) {

      const code = (data && data.error) || "ERROR";

      if (auth && (
        response.status === 401 ||
        code === "NOT_AUTHENTICATED"
      )) {

        Auth.clear();

        window.location.href = "/login?expired=1";
      }

      throw new ApiError(
        code,
        ERROR_MESSAGES[code] ||
        (data && data.message) ||
        "An unexpected error occurred.",
        response.status,
        data && data.details
      );
    }

    return data;
  },


  // AUTENTIKIMI

  login(username, password) {

    return this.request("/auth/login", {
      method: "POST",
      body: { username, password },
      auth: false
    });

  },

  logout() {

    return this.request("/auth/logout", {
      method: "POST"
    });

  },


  // MENAXHIMI I DERGESAVE

  listShipments(filters = {}) {

    const params = new URLSearchParams();

    Object.entries(filters).forEach(([key, value]) => {

      if (
        value !== "" &&
        value !== null &&
        value !== undefined
      ) {
        params.append(key, value);
      }

    });

    const query = params.toString();

    return this.request(
      "/shipments" + (query ? "?" + query : "")
    );

  },

  getShipment(id) {

    return this.request(`/shipments/${id}`);

  },

  createShipment(data) {

    return this.request("/shipments", {
      method: "POST",
      body: data
    });

  },

  updateShipment(id, data) {

    return this.request(`/shipments/${id}`, {
      method: "PATCH",
      body: data
    });

  },

  cancelShipment(id, note) {

    return this.request(`/shipments/${id}`, {
      method: "DELETE",
      body: { note }
    });

  },

  assignCourier(id, courierId) {

    return this.request(`/shipments/${id}/assign`, {
      method: "PATCH",
      body: { courier_id: courierId }
    });

  },

  changeStatus(id, status, note = "") {

    return this.request(`/shipments/${id}/status`, {
      method: "PATCH",
      body: { status, note }
    });

  },


  // GJURMIMI PUBLIK

  track(code) {

    return this.request(
      `/track/${encodeURIComponent(code)}`,
      { auth: false }
    );

  },


  // STATISTIKAT

  stats() {

    return this.request("/stats");

  },


  // MENAXHIMI I KORRIEREVE

  couriers(page = 1) {

    return this.request(`/couriers?page=${page}`);

  },


  // KERKESA 7 - Leximi i te gjitha faqeve

  async allCouriers() {

    const couriers = [];

    let page = 1;

    while (true) {

      const data = await this.couriers(page);

      couriers.push(...data.results);

      if (!data.next) {
        break;
      }

      page++;
    }

    return couriers;
  },


  createCourier(data) {

    return this.request("/couriers", {
      method: "POST",
      body: data
    });

  },

  updateCourier(id, data) {

    return this.request(`/couriers/${id}`, {
      method: "PATCH",
      body: data
    });

  },

};
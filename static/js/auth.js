/*
 * auth.js - Menaxhimi i sesionit te perdoruesit.
 *
 * Autentikimi behet permes cookie HttpOnly.
 * Token-i nuk ruhet me ne localStorage.
 */

const Auth = {
  session: null,
  timer: null,

  init() {
    // Largon te dhenat e autentikimit te versionit te vjeter
    try {
      localStorage.removeItem("dergesat_token");
      localStorage.removeItem("dergesat_user");
    } catch (e) {
      /* asgje */
    }

    const element = document.getElementById("shipquick-session");

    if (element) {
      this.session = JSON.parse(element.textContent);
      this.checkExpiry();
    }
  },

  getUser() {
    if (!this.session) return null;

    if (Date.now() >= Date.parse(this.session.expires_at)) {
      return null;
    }

    return this.session.user;
  },

  checkExpiry() {
    if (!this.session) return;

    const remaining =
      Date.parse(this.session.expires_at) - Date.now();

    if (remaining <= 0) {
      this.clear();
      window.location.replace("/login?expired=1");
      return;
    }

    // Ridrejton perdoruesin kur sesioni skadon
    this.timer = setTimeout(() => {
      this.checkExpiry();
    }, remaining);
  },

  clear() {
    clearTimeout(this.timer);
    this.session = null;
  },

  homeFor(user) {
    return user && user.role === "ADMIN"
      ? "/dashboard"
      : "/courier";
  },

  require(roles) {
    const user = this.getUser();

    if (!user) {
      window.location.replace("/login?expired=1");
      return null;
    }

    if (roles && !roles.includes(user.role)) {
      window.location.replace(this.homeFor(user));
      return null;
    }

    return user;
  },

  async logout() {
    try {
      await Api.logout();

      this.clear();
      window.location.replace("/login");

    } catch (e) {
      if (e.code !== "NOT_AUTHENTICATED") {
        alert(e.message);
      }
    }
  },
};

Auth.init();
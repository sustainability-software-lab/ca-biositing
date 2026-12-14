/* BioCirV Portal Login & Dev Session Switcher controller */

(function () {
  "use strict";

  function getNextRedirectTarget() {
    try {
      var params = new URLSearchParams(window.location.search);
      var next = params.get("next");
      if (
        next &&
        next.startsWith("/") &&
        !next.startsWith("//") &&
        next.indexOf("\\") === -1
      ) {
        return next;
      }
    } catch (_err) {
      /* URLSearchParams unavailable */
    }
    return null;
  }

  function showFeedback(msg, isErr) {
    var el = document.getElementById("login-feedback");
    if (!el) return;
    el.style.display = "block";
    el.className =
      "alert mt-3 py-2 small " + (isErr ? "alert-danger" : "alert-success");
    el.textContent = msg;
  }

  function refreshMe() {
    fetch("/v1/qc/auth/me", { credentials: "same-origin" })
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (data) {
        var stateEl = document.getElementById("session-auth-state");
        if (!data) {
          if (stateEl) stateEl.textContent = "Not Signed In";
          return;
        }
        if (stateEl) {
          stateEl.textContent = data.authenticated
            ? "Authenticated (" + (data.auth_mode || "cookie") + ")"
            : "Unauthenticated";
        }
        var emailEl = document.getElementById("session-user-email");
        var roleEl = document.getElementById("session-user-role");
        var countEl = document.getElementById("session-assigned-count");
        if (emailEl) emailEl.textContent = data.email || "anonymous";
        if (roleEl) roleEl.textContent = data.role || "analyst";
        if (countEl) {
          countEl.textContent = String(data.assigned_open_count || 0);
        }
      })
      .catch(function () {
        var stateEl = document.getElementById("session-auth-state");
        if (stateEl) stateEl.textContent = "Offline / Static Preview";
      });
  }

  function verifyGoogleIdToken(tok) {
    if (!tok) {
      showFeedback("Missing Google ID token.", true);
      return;
    }
    fetch("/v1/qc/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ id_token: tok, credential: tok }),
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (res) {
        if (res && res.authenticated) {
          showFeedback(
            "Google OAuth verified for " + res.email + " (" + res.role + ")",
            false,
          );
          refreshMe();
          var nextUrl = getNextRedirectTarget() || "/v1/dashboards/index.html";
          setTimeout(function () {
            window.location.replace(nextUrl);
          }, 350);
        } else {
          showFeedback(
            (res && res.detail) || "Google token verification failed.",
            true,
          );
        }
      })
      .catch(function () {
        showFeedback("Could not reach /v1/qc/auth/google endpoint.", true);
      });
  }

  function initGoogleSignInButton() {
    var statusEl = document.getElementById("google-gsi-status");
    var btnContainer = document.getElementById("google-gsi-button");
    fetch("/v1/qc/auth/config", { credentials: "same-origin" })
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (cfg) {
        var clientId =
          cfg && cfg.google_client_id
            ? String(cfg.google_client_id).trim()
            : "";
        if (!clientId) {
          if (statusEl) {
            statusEl.textContent =
              "GOOGLE_CLIENT_ID not configured on this server (use Localhost Dev Switcher or manual token).";
          }
          return;
        }
        var attempts = 0;
        function waitForGoogleGsi() {
          attempts += 1;
          if (
            window.google &&
            window.google.accounts &&
            window.google.accounts.id
          ) {
            window.google.accounts.id.initialize({
              client_id: clientId,
              callback: function (response) {
                if (response && response.credential) {
                  verifyGoogleIdToken(response.credential);
                }
              },
            });
            if (btnContainer) {
              window.google.accounts.id.renderButton(btnContainer, {
                theme: "filled_blue",
                size: "large",
                text: "signin_with",
                shape: "pill",
                width: 280,
              });
            }
            if (statusEl) {
              statusEl.textContent =
                "Click 'Sign in with Google' using your @lbl.gov, @ucdavis.edu, or @beamcircular.org account.";
            }
          } else if (attempts > 40) {
            if (statusEl) {
              statusEl.textContent =
                "Google Identity script blocked or unavailable. Use manual token below.";
            }
          } else {
            setTimeout(waitForGoogleGsi, 150);
          }
        }
        waitForGoogleGsi();
      })
      .catch(function () {
        if (statusEl) {
          statusEl.textContent =
            "Static preview mode (no backend /v1/qc/auth/config).";
        }
      });
  }

  var devBtns = document.querySelectorAll("[data-dev-email]");
  for (var i = 0; i < devBtns.length; i++) {
    devBtns[i].addEventListener("click", function (ev) {
      var btn = ev.currentTarget;
      var email = btn.getAttribute("data-dev-email");
      var name = btn.getAttribute("data-dev-name");
      var emailInp = document.getElementById("input-dev-email");
      var nameInp = document.getElementById("input-dev-name");
      if (emailInp) emailInp.value = email;
      if (nameInp) nameInp.value = name;
      submitDevLogin(email, name);
    });
  }

  function submitDevLogin(email, name) {
    fetch("/v1/qc/auth/dev-login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ email: email, name: name }),
    })
      .then(function (r) {
        return r.json().then(function (d) {
          return { ok: r.ok, data: d };
        });
      })
      .then(function (res) {
        if (!res.ok) {
          showFeedback(
            (res.data && res.data.detail) || "Dev login disabled on this host.",
            true,
          );
          return;
        }
        showFeedback(
          "Active session set to " +
            (res.data.email || email) +
            " (" +
            (res.data.role || "analyst") +
            ")",
          false,
        );
        refreshMe();
        var nextUrl = getNextRedirectTarget() || "/v1/dashboards/index.html";
        setTimeout(function () {
          window.location.replace(nextUrl);
        }, 350);
      })
      .catch(function () {
        showFeedback("Local preview session set to " + email, false);
      });
  }

  var devForm = document.getElementById("dev-login-form");
  if (devForm) {
    devForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var emailInp = document.getElementById("input-dev-email");
      var nameInp = document.getElementById("input-dev-name");
      submitDevLogin(
        emailInp ? emailInp.value : "",
        nameInp ? nameInp.value : "",
      );
    });
  }

  var googleForm = document.getElementById("google-token-form");
  if (googleForm) {
    googleForm.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var tokInp = document.getElementById("input-google-id-token");
      var tok = tokInp ? tokInp.value.trim() : "";
      verifyGoogleIdToken(tok);
    });
  }

  var logoutBtn = document.getElementById("btn-logout");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", function () {
      fetch("/v1/qc/auth/logout", {
        method: "POST",
        credentials: "same-origin",
      }).finally(function () {
        showFeedback("Signed out of portal session.", false);
        refreshMe();
      });
    });
  }

  initGoogleSignInButton();
  refreshMe();
})();

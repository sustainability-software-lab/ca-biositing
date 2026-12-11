/* BioCirV 5-Product Portal Gallery role session & bug modal controller */

(function () {
  "use strict";

  var galleryState = {
    email: "analyst@lbl.gov",
    role: "analyst",
    assignedOpenCount: 0,
  };

  function applyGalleryRoleUI() {
    var isAdmin = galleryState.role === "admin";
    var emailEl = document.getElementById("gallery-user-email");
    var roleEl = document.getElementById("gallery-user-role");
    if (emailEl) emailEl.textContent = galleryState.email;
    if (roleEl) roleEl.textContent = galleryState.role;

    var badgeText =
      "My Assigned Reviews (" +
      String(galleryState.assignedOpenCount || 0) +
      ")";
    var b1 = document.getElementById("badge-my-assigned-reviews");
    var b2 = document.getElementById("card4-assigned-reviews-badge");
    if (b1) b1.textContent = badgeText;
    if (b2) b2.textContent = badgeText;

    // Role-aware gating for Product 5 (Admin-only DB Environment Drift Dashboard)
    var heroLink5 = document.getElementById("hero-link-product5");
    var btnOpen5 = document.getElementById("btn-open-product5");
    var lockBadge5 = document.getElementById("product5-lock-badge");
    var notice5 = document.getElementById("product5-analyst-notice");
    var card5 = document.getElementById("product-card-5-drift");

    if (heroLink5) {
      heroLink5.style.display = isAdmin ? "inline-block" : "none";
    }
    if (btnOpen5) {
      btnOpen5.style.display = isAdmin ? "inline-block" : "none";
    }
    if (lockBadge5) {
      lockBadge5.textContent = isAdmin
        ? "🔓 Admin Unlocked"
        : "🔒 Admin Role Required";
      lockBadge5.className = "badge " + (isAdmin ? "bg-success" : "bg-danger");
    }
    if (notice5) {
      notice5.style.display = isAdmin ? "none" : "block";
    }
    if (card5) {
      card5.setAttribute("data-role-state", isAdmin ? "unlocked" : "locked");
    }

    if (typeof document.querySelectorAll === "function") {
      var adminCategoryCards =
        document.querySelectorAll(
          '.category-section [data-admin-only="true"]',
        ) || [];
      for (var i = 0; i < adminCategoryCards.length; i++) {
        var adminCard = adminCategoryCards[i];
        if (adminCard && adminCard.style) {
          adminCard.style.display = isAdmin ? "" : "none";
        }
        if (adminCard && typeof adminCard.setAttribute === "function") {
          adminCard.setAttribute(
            "data-role-state",
            isAdmin ? "unlocked" : "locked",
          );
        }
      }

      var deferredAdminImgs =
        document.querySelectorAll("img[data-admin-src]") || [];
      for (var j = 0; j < deferredAdminImgs.length; j++) {
        var imgEl = deferredAdminImgs[j];
        if (!imgEl || typeof imgEl.getAttribute !== "function") continue;
        var adminSrc = imgEl.getAttribute("data-admin-src");
        if (isAdmin && adminSrc) {
          if (imgEl.getAttribute("src") !== adminSrc) {
            if (typeof imgEl.setAttribute === "function") {
              imgEl.setAttribute("src", adminSrc);
            }
            imgEl.src = adminSrc;
          }
        } else if (!isAdmin) {
          if (typeof imgEl.removeAttribute === "function") {
            imgEl.removeAttribute("src");
          } else if (typeof imgEl.setAttribute === "function") {
            imgEl.setAttribute("src", "");
          }
        }
      }

      var categorySections =
        document.querySelectorAll(".category-section") || [];
      for (var k = 0; k < categorySections.length; k++) {
        var secEl = categorySections[k];
        if (!secEl || !secEl.style) continue;
        if (isAdmin) {
          secEl.style.display = "";
          continue;
        }
        var secCards =
          typeof secEl.querySelectorAll === "function"
            ? secEl.querySelectorAll(".col") || []
            : [];
        var nonAdminCount = 0;
        for (var m = 0; m < secCards.length; m++) {
          var cEl = secCards[m];
          var isCardAdmin =
            cEl &&
            typeof cEl.getAttribute === "function" &&
            cEl.getAttribute("data-admin-only") === "true";
          if (!isCardAdmin) {
            nonAdminCount += 1;
          }
        }
        secEl.style.display = nonAdminCount > 0 ? "" : "none";
      }
    }
  }

  function fetchPortalSession() {
    fetch("/v1/qc/auth/me", { credentials: "same-origin" })
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (data) {
        if (data && data.email) {
          galleryState.email = data.email;
          galleryState.role = data.role || "analyst";
          if (typeof data.assigned_open_count === "number") {
            galleryState.assignedOpenCount = data.assigned_open_count;
          }
        }
        applyGalleryRoleUI();
      })
      .catch(function () {
        applyGalleryRoleUI();
      });
  }

  if (typeof window !== "undefined" && "BroadcastChannel" in window) {
    try {
      var bc = new BroadcastChannel("biocirv_qc_decisions");
      if (typeof bc.unref === "function") {
        bc.unref();
      }
      bc.onmessage = function () {
        fetchPortalSession();
      };
    } catch (_err) {
      /* BroadcastChannel unavailable */
    }
  }

  var toggleBtn = document.getElementById("btn-gallery-toggle-role");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      if (galleryState.role === "admin") {
        galleryState.role = "analyst";
        galleryState.email = "analyst@lbl.gov";
      } else {
        galleryState.role = "admin";
        galleryState.email = "admin@lbl.gov";
      }
      applyGalleryRoleUI();
    });
  }

  if (typeof initBugReportModal === "function") {
    initBugReportModal("5-Product Portal Gallery", {
      getDiagnostics: function (pageLabel) {
        return {
          page: pageLabel,
          resource: "all",
          domainTab:
            "portal_gallery (" + (galleryState.role || "analyst") + ")",
          qcFilter: "pass",
          queryString:
            (typeof window !== "undefined" &&
              window.location &&
              window.location.search) ||
            "(none)",
        };
      },
    });
  }

  applyGalleryRoleUI();
  fetchPortalSession();
})();

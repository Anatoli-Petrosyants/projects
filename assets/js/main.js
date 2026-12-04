(function () {
  "use strict";

  /* ---- theme toggle ---- */
  var root = document.documentElement;
  var toggle = document.querySelector(".theme-toggle");

  function systemPrefersLight() {
    return window.matchMedia("(prefers-color-scheme: light)").matches;
  }

  if (toggle) {
    toggle.addEventListener("click", function () {
      var current = root.getAttribute("data-theme");
      var effective = current || (systemPrefersLight() ? "light" : "dark");
      var next = effective === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("theme", next); } catch (e) {}
      toggle.setAttribute("aria-label", next === "dark" ? "Switch to light theme" : "Switch to dark theme");
    });
  }

  /* ---- reveal on scroll ---- */
  var revealables = document.querySelectorAll(".reveal");
  if (revealables.length) {
    if (!("IntersectionObserver" in window)) {
      revealables.forEach(function (el) { el.classList.add("is-visible"); });
    } else {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            io.unobserve(entry.target);
          }
        });
      /* threshold 0: any visible pixel counts. A fraction of a tall element
         (the stacked showcase on a phone runs to thousands of pixels) left a
         screenful of blank page before it faded in. */
      }, { rootMargin: "0px 0px -8% 0px", threshold: 0 });
      revealables.forEach(function (el) { io.observe(el); });
    }
  }

  /* ---- section-aware nav ---- */
  /* On the home page the nav links are in-page anchors, so mark the one whose
     section is under the header; and park the floating contact button while
     the contact section it points at is already on screen. */
  if ("IntersectionObserver" in window) {
    var navLinks = {};
    document.querySelectorAll('.nav__links a[href^="./#"], .nav__links a[href^="#"]').forEach(function (a) {
      navLinks[a.getAttribute("href").split("#")[1]] = a;
    });
    /* every section counts, not only the linked ones: scrolling into Skills
       should clear "Work" rather than leave it lit */
    var sections = Array.prototype.slice.call(document.querySelectorAll("main section[id]"));
    if (Object.keys(navLinks).length && sections.length) {
      var inBand = {};
      var spy = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) { inBand[entry.target.id] = entry.isIntersecting; });
        var current = null;
        sections.forEach(function (section) { if (inBand[section.id]) current = section.id; });
        Object.keys(navLinks).forEach(function (id) {
          navLinks[id].classList.toggle("is-active", id === current);
        });
      /* a thin band just under the sticky header decides which section is current */
      }, { rootMargin: "-90px 0px -70% 0px" });
      sections.forEach(function (section) { spy.observe(section); });
    }

    var fab = document.querySelector(".fab");
    var contact = document.getElementById("contact");
    if (fab && contact) {
      new IntersectionObserver(function (entries) {
        fab.classList.toggle("is-hidden", entries[0].isIntersecting);
      }, { threshold: 0.15 }).observe(contact);
    }
  }

  /* ---- contribution graph ---- */
  /* On a narrow screen the calendar scrolls; open it on the latest weeks, the
     way GitHub does, rather than on the oldest ones. */
  document.querySelectorAll(".calendar__scroll").forEach(function (scroller) {
    scroller.scrollLeft = scroller.scrollWidth;
  });

  /* ---- work showcase ---- */
  /* Each phone steps through its screenshots while it is mostly on screen,
     and pauses while the pointer is over its card. The screens after the first
     wait in data-src until their phone first plays, so the home page does not
     fetch every screenshot on load. Reduced motion keeps the first screen. */
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var phones = document.querySelectorAll(".showcase .device");
  if (phones.length && !reduceMotion && "IntersectionObserver" in window) {
    phones.forEach(function (phone) {
      var track = phone.querySelector(".device__track");
      var screens = track.querySelectorAll("img");
      var dots = phone.querySelectorAll(".device__dots span");
      if (screens.length < 2) return;
      var item = phone.closest(".showcase__item");
      var current = 0, timer = 0, visible = false, hovered = false, loaded = false;

      function show(index) {
        current = index % screens.length;
        track.style.transform = "translateX(" + (-100 * current) + "%)";
        dots.forEach(function (dot, i) { dot.classList.toggle("is-current", i === current); });
      }
      function update() {
        var play = visible && !hovered && !document.hidden;
        if (play && !loaded) {
          loaded = true;
          screens.forEach(function (img) {
            if (img.dataset.src) { img.src = img.dataset.src; img.removeAttribute("data-src"); }
          });
        }
        if (play && !timer) {
          timer = window.setInterval(function () { show(current + 1); }, 2800);
        } else if (!play && timer) {
          window.clearInterval(timer);
          timer = 0;
        }
      }

      show(0);
      new IntersectionObserver(function (entries) {
        visible = entries[0].isIntersecting;
        update();
      }, { threshold: 0.45 }).observe(phone);
      item.addEventListener("mouseenter", function () { hovered = true; update(); });
      item.addEventListener("mouseleave", function () { hovered = false; update(); });
      document.addEventListener("visibilitychange", update);
    });
  }

  /* Filter pills: shown only here, since without JS they could not filter. */
  var filter = document.querySelector(".work-filter");
  if (filter) {
    var filterButtons = filter.querySelectorAll("[data-filter]");
    var showcaseItems = document.querySelectorAll(".showcase__item");
    filter.hidden = false;
    filterButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        var wanted = button.dataset.filter;
        filterButtons.forEach(function (b) { b.setAttribute("aria-pressed", String(b === button)); });
        showcaseItems.forEach(function (it) {
          it.hidden = wanted !== "all" && it.dataset.ownership !== wanted;
        });
      });
    });
  }

  /* ---- screenshot lightbox ---- */
  /* A thumbnail is only 270px wide, so tapping one opens the same file in a
     modal <dialog> sized to the viewport, with the arrow keys and the on-screen
     arrows walking the strip without closing it. */
  function lightbox(gallery) {
    var dialog = gallery.querySelector("[data-gallery-lightbox]");
    var openers = gallery.querySelectorAll("[data-gallery-open]");
    /* no <dialog> support: the thumbnails stay plain, scrollable pictures */
    if (!dialog || !openers.length || typeof dialog.showModal !== "function") {
      if (dialog) dialog.remove();
      openers.forEach(function (button) { button.style.cursor = "default"; });
      return;
    }

    var figure = dialog.querySelector("[data-lightbox-figure]");
    var counter = dialog.querySelector("[data-lightbox-count]");
    var steps = dialog.querySelectorAll("[data-lightbox-step]");
    var closer = dialog.querySelector("[data-lightbox-close]");
    var thumbs = [];
    openers.forEach(function (button) { thumbs.push(button.querySelector("img")); });
    var index = 0;
    var opener = null;

    function show(wanted) {
      index = (wanted + thumbs.length) % thumbs.length;
      var thumb = thumbs[index];
      var big = document.createElement("img");
      big.className = "lightbox__image";
      /* the attributes, not the layout size: these are the file's real pixels */
      big.width = Number(thumb.getAttribute("width"));
      big.height = Number(thumb.getAttribute("height"));
      big.alt = thumb.alt;
      big.decoding = "async";
      big.src = thumb.currentSrc || thumb.src;
      figure.textContent = "";
      figure.appendChild(big);
      counter.textContent = index + 1 + " of " + thumbs.length;
      steps.forEach(function (button) { button.hidden = thumbs.length < 2; });
      /* keep the strip behind the dialog on the screenshot being looked at */
      openers[index].scrollIntoView({ block: "nearest", inline: "nearest" });
    }

    openers.forEach(function (button) {
      button.addEventListener("click", function () {
        opener = button;
        show(Number(button.getAttribute("data-gallery-open")));
        document.documentElement.classList.add("is-lightbox-open");
        dialog.showModal();
        /* the dialog, not the close button: focusing a control would ring it */
        dialog.focus();
      });
    });

    steps.forEach(function (button) {
      button.addEventListener("click", function () {
        show(index + Number(button.getAttribute("data-lightbox-step")));
      });
    });

    if (closer) {
      closer.addEventListener("click", function () { dialog.close(); });
    }

    /* the figure is centred in a full-viewport dialog, so anything outside it
       is backdrop as far as the visitor is concerned */
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog || event.target === figure) dialog.close();
    });

    dialog.addEventListener("keydown", function (event) {
      if (event.key === "ArrowRight") { event.preventDefault(); show(index + 1); }
      else if (event.key === "ArrowLeft") { event.preventDefault(); show(index - 1); }
    });

    /* Escape closes natively, so undo the scroll lock on the event, not the button */
    dialog.addEventListener("close", function () {
      document.documentElement.classList.remove("is-lightbox-open");
      figure.textContent = "";
      if (opener) opener.focus();
    });
  }

  /* ---- screenshot galleries ---- */
  document.querySelectorAll("[data-gallery]").forEach(function (gallery) {
    var viewport = gallery.querySelector(".gallery__viewport");
    var buttons = gallery.querySelectorAll("[data-gallery-step]");
    if (!viewport || !buttons.length) return;

    function go(direction) {
      /* each arrow runs the strip all the way to its end */
      var target = direction > 0 ? viewport.scrollWidth - viewport.clientWidth : 0;
      if (typeof viewport.scrollTo === "function") {
        viewport.scrollTo({ left: target, behavior: "smooth" });
      } else {
        viewport.scrollLeft = target;
      }
      /* Safari fires no scroll event when the position is already at an end */
      setTimeout(sync, 400);
    }

    function sync() {
      var max = viewport.scrollWidth - viewport.clientWidth;
      var left = viewport.scrollLeft;
      buttons.forEach(function (button) {
        /* nothing to scroll at all: no arrows */
        button.hidden = max <= 2;
        /* parked at that end: keep the arrow in place but dim and inert */
        var forward = button.getAttribute("data-gallery-step") === "1";
        button.disabled = forward ? left >= max - 2 : left <= 2;
      });
    }

    buttons.forEach(function (button) {
      button.addEventListener("click", function () {
        go(Number(button.getAttribute("data-gallery-step")));
      });
    });

    var pending = false;
    viewport.addEventListener("scroll", function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; sync(); });
    }, { passive: true });

    window.addEventListener("resize", sync);
    lightbox(gallery);
    /* images are lazy, so scrollWidth only settles once they have loaded */
    viewport.querySelectorAll("img").forEach(function (image) {
      if (!image.complete) image.addEventListener("load", sync, { once: true });
    });
    sync();
  });

  /* ---- analytics events ---- */
  // GoatCounter counts page views on its own; these are the clicks that leave
  // the page and would otherwise go unrecorded. A no-op when count.js is
  // blocked or not configured.
  function track(path, title) {
    if (window.goatcounter && typeof window.goatcounter.count === "function") {
      window.goatcounter.count({ path: path, title: title || path, event: true });
    }
  }

  document.addEventListener("click", function (event) {
    var a = event.target.closest && event.target.closest("a[href]");
    if (!a) return;
    var href = a.getAttribute("href");
    if (a.hasAttribute("download")) {
      track("download-" + href.split("/").pop(), "Download " + href.split("/").pop());
    } else if (href.indexOf("mailto:") === 0) {
      track("click-email", "Email link");
    } else if (href.indexOf("tel:") === 0) {
      track("click-phone", "Phone link");
    } else if (a.host && a.host !== location.host) {
      track("outbound-" + a.host + a.pathname, a.textContent.trim() || a.host);
    }
  });

  /* ---- contact form -> mailto ---- */
  var form = document.querySelector("[data-mailto-form]");
  if (!form) return;

  var mailTo = form.getAttribute("data-mailto-form");

  function setError(input, message) {
    var slot = input.parentElement.querySelector(".error");
    if (slot) slot.textContent = message || "";
    input.setAttribute("aria-invalid", message ? "true" : "false");
  }

  function validate() {
    var ok = true;
    var name = form.elements.name;
    var message = form.elements.message;

    if (!name.value.trim()) { setError(name, "Please enter your name."); ok = false; }
    else setError(name, "");

    if (message.value.trim().length < 10) {
      setError(message, "Please write at least 10 characters."); ok = false;
    } else setError(message, "");

    return ok;
  }

  /* once a field has been flagged, clear the message as soon as it is fixed
     rather than waiting for the next submit */
  form.addEventListener("input", function (event) {
    if (event.target.getAttribute("aria-invalid") === "true") validate();
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!validate()) {
      var firstBad = form.querySelector('[aria-invalid="true"]');
      if (firstBad) firstBad.focus();
      return;
    }

    var name = form.elements.name.value.trim();
    var topic = form.elements.topic ? form.elements.topic.value : "";
    var message = form.elements.message.value.trim();

    var subject = topic ? topic + ": " + name : "Portfolio enquiry from " + name;
    var body = message + "\n\n" + name;

    track("contact-form" + (topic ? "-" + topic.toLowerCase().replace(/\W+/g, "-") : ""),
      "Contact form" + (topic ? ": " + topic : ""));

    window.location.href =
      "mailto:" + mailTo +
      "?subject=" + encodeURIComponent(subject) +
      "&body=" + encodeURIComponent(body);

    var status = form.querySelector("[data-form-status]");
    if (status) {
      status.textContent = "Opening your email app… if nothing happens, email " + mailTo + " directly.";
    }
  });
})();

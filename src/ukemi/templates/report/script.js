"use strict";
(() => {
  const base = document.title;
  const open = () => {
    const view = document.querySelector(".view:target") || document.getElementById("overview");
    document.title = view.dataset.name ? `${base}, ${view.dataset.name}` : base;
    const tab = view.id === "map" ? "map" : "overview";
    for (const link of document.querySelectorAll("[data-tab]")) {
      if (link.dataset.tab === tab) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    }
    return view;
  };
  open();
  window.addEventListener("hashchange", () => {
    const heading = open().querySelector("h1");
    window.scrollTo(0, 0);
    if (heading !== null) {
      heading.tabIndex = -1; // focusable by the script only, never by Tab
      heading.focus({ preventScroll: true });
    }
  });

  for (const button of document.querySelectorAll("[data-copy]")) {
    const source = document.getElementById(button.dataset.copy);
    button.hidden = false;
    button.addEventListener("click", () => {
      navigator.clipboard.writeText(source.textContent).then(() => {
        button.textContent = "Copied";
      });
    });
  }

  const tip = document.getElementById("tip");
  const show = (node) => {
    tip.textContent = node.getAttribute("aria-label");
    tip.classList.add("shown");
    const box = node.getBoundingClientRect();
    const room = document.documentElement.clientWidth - tip.offsetWidth - 8;
    tip.style.left = `${window.scrollX + Math.max(8, Math.min(box.left, room))}px`;
    tip.style.top = `${window.scrollY + box.bottom + 8}px`;
  };
  const hide = () => tip.classList.remove("shown");
  for (const node of document.querySelectorAll("[data-tip]")) {
    node.addEventListener("mouseenter", () => show(node));
    node.addEventListener("focus", () => show(node));
    node.addEventListener("mouseleave", hide);
    node.addEventListener("blur", hide);
  }
})();

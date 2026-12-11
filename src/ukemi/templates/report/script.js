"use strict";
(() => {
  const tip = document.getElementById("tip");
  let pinned = null;
  const show = (cell) => {
    const lines = cell.dataset.tip.split("\n").map((text) => {
      const line = document.createElement("div");
      line.textContent = text;
      return line;
    });
    tip.replaceChildren(...lines);
    tip.classList.add("shown");
    const box = cell.getBoundingClientRect();
    const room = document.documentElement.clientWidth - tip.offsetWidth - 8;
    tip.style.left = `${window.scrollX + Math.max(8, Math.min(box.left, room))}px`;
    tip.style.top = `${window.scrollY + box.bottom + 8}px`;
  };
  const hide = () => {
    if (pinned === null) {
      tip.classList.remove("shown");
    }
  };
  const steps = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] };
  for (const map of document.querySelectorAll("[data-map]")) {
    const cells = Array.from(map.querySelectorAll("[data-cell]"));
    const centre = (cell) => {
      const box = cell.getBoundingClientRect();
      return [box.left + box.width / 2, box.top + box.height / 2];
    };
    const nearest = (from, [dx, dy]) => {
      const [fx, fy] = centre(from);
      let best = null;
      let score = Infinity;
      for (const cell of cells) {
        const [x, y] = centre(cell);
        const along = (x - fx) * dx + (y - fy) * dy;
        const across = Math.abs((x - fx) * dy) + Math.abs((y - fy) * dx);
        if (cell !== from && along > 0 && along + 2 * across < score) {
          score = along + 2 * across;
          best = cell;
        }
      }
      return best;
    };
    const move = (from, to) => {
      if (to !== null) {
        from.tabIndex = -1;
        to.tabIndex = 0;
        to.focus();
      }
    };
    for (const cell of cells) {
      cell.addEventListener("mouseenter", () => show(cell));
      cell.addEventListener("mouseleave", hide);
      cell.addEventListener("focus", () => show(cell));
      cell.addEventListener("blur", () => {
        pinned = null;
        hide();
      });
      cell.addEventListener("keydown", (event) => {
        if (event.key in steps) {
          move(cell, nearest(cell, steps[event.key]));
        } else if (event.key === "Home" || event.key === "End") {
          move(cell, event.key === "Home" ? cells[0] : cells[cells.length - 1]);
        } else if (event.key === "Enter" || event.key === " ") {
          pinned = pinned === cell ? null : cell;
          show(cell);
        } else if (event.key === "Escape") {
          pinned = null;
          tip.classList.remove("shown");
          return;
        } else {
          return;
        }
        event.preventDefault();
      });
    }
  }
})();

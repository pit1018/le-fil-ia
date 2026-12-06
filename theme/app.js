// Filtres par thème, recherche, « nouveau », heure relative, rechargement discret.
const $ = (s, el = document) => [...el.querySelectorAll(s)];
const buttons = $(".cats button"), input = document.querySelector(".search input");
const entries = $("[data-text]"), blocks = $(".day, .bref-day"), empty = document.querySelector(".empty");
let cat = "all";

function apply() {
  const q = input ? input.value.trim().toLowerCase() : "";
  const filtering = cat !== "all" || q !== "";
  document.body.classList.toggle("filtering", filtering);
  let shown = 0;
  for (const e of entries) {
    const ok = (cat === "all" || e.dataset.cat === cat) && (!q || e.dataset.text.includes(q));
    e.hidden = !ok;
    if (ok && (filtering || !e.classList.contains("in-une"))) shown++;
  }
  for (const b of blocks) {
    b.hidden = !b.querySelector("[data-text]:not([hidden])");
    for (const d of $("details", b)) d.open = filtering || d.dataset.open === "1";
  }
  if (empty) empty.hidden = shown > 0;
}
for (const b of buttons) {
  b.addEventListener("click", () => {
    cat = b.dataset.filter;
    for (const x of buttons) x.setAttribute("aria-pressed", String(x === b));
    apply();
  });
}
if (input) input.addEventListener("input", apply);
for (const d of $(".bref details")) d.addEventListener("toggle", () => { if (!document.body.classList.contains("filtering")) d.dataset.open = d.open ? "1" : ""; });

const now = Date.now() / 1000;
for (const e of $("[data-ts]")) {
  if (now - Number(e.dataset.ts) < 3 * 3600) {
    const meta = e.querySelector(".meta");
    if (meta) meta.insertAdjacentHTML("beforeend", '<span class="new">nouveau</span>');
  }
}

const rel = document.querySelector("[data-rel]");
function relTime() {
  if (!rel) return;
  const m = Math.round((Date.now() / 1000 - Number(rel.dataset.rel)) / 60);
  rel.textContent = m < 1 ? "à l'instant" : m < 60 ? `il y a ${m} min` : m < 24 * 60 ? `il y a ${Math.floor(m / 60)} h` : rel.textContent;
}
relTime();
setInterval(relTime, 60 * 1000);

// Le site se régénère toutes les heures : on recharge en douce si personne n'est en train de chercher.
setInterval(() => {
  if (document.visibilityState === "visible" && !document.body.classList.contains("filtering")) location.reload();
}, 20 * 60 * 1000);

(() => {
  const form = document.getElementById("filters");
  const q = document.getElementById("q");
  const category = document.getElementById("category");
  const apply = () => {
    const needle = q.value.trim().toLowerCase();
    let total = 0;
    document.querySelectorAll("main section").forEach((section) => {
      let shown = 0;
      section.querySelectorAll("article").forEach((a) => {
        a.hidden = !((!category.value || a.dataset.category === category.value) &&
                     a.textContent.toLowerCase().includes(needle));
        if (!a.hidden) shown++;
      });
      section.hidden = !shown;
      total += shown;
    });
    document.getElementById("empty").hidden = total > 0 || !document.querySelector("main section");
  };
  form.hidden = false;
  form.addEventListener("input", apply);
  form.addEventListener("submit", (e) => e.preventDefault());
  apply();
})();

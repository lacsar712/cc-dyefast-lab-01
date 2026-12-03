/* 色牢度染厂台 · recipes */
(function () {
  function renderPending(page) {
    const host = document.getElementById("pending-cloth");
    if (!host) return;
    const lots = (page && page.pending_cloth_lots) || [];
    if (!lots.length) {
      host.innerHTML = "<span class='st-ok'>无待点收坯布，均可按规程定方</span>";
      return;
    }
    host.innerHTML = "<ul>" + lots.map((c) =>
      `<li><span class="st-warn">${DF.esc(c.status)}</span> · <strong>${DF.esc(c.lot_no)}</strong> · ${DF.esc(c.fabric || "")} —— 禁止定方</li>`
    ).join("") + "</ul>";
  }

  DF.bindPage({
    active: 'recipes',
    apiBase: '/api/recipes',
    preferredKeys: ['id', 'recipe_no', 'lot_no', 'dye_code', 'status', 'note'],
    formMap: {},
    onRefresh: (data) => renderPending(data.page),
  });
})();

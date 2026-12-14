const $ = (id) => document.getElementById(id);
const val = (id) => $(id).value.trim();
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const fmtMoney = (n) => Number(n || 0).toLocaleString("vi-VN") + " đ";
const fmtDate = (d) => (d ? new Date(d).toLocaleString("vi-VN") : "-");
const qs = (obj) => new URLSearchParams(Object.entries(obj).filter(([, v]) => v !== "" && v != null));
const setRows = (id, list, cols, fn, empty = "Không có dữ liệu.") => {
  $(id).innerHTML = list.length ? list.map(fn).join("") : `<tr><td colspan="${cols}" style="text-align:center;color:#8f98aa;">${empty}</td></tr>`;
};

let token = localStorage.getItem("order_auth_token") || "";
let currentTab = "overview", page = 1, limit = 20, total = 0;
let orderList = [], productList = [], emailList = [], searchTimer = null, lastPredict = null;
const charts = {};

function showNotice(msg) {
  const el = $("notice");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3000);
}

function setAuthAlert(type, html = "") {
  $("authAlert").className = type ? `alert alert-${type}` : "alert hidden";
  $("authAlert").innerHTML = html;
}

async function callApi(url, method = "GET", body = null) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    doLogout(true);
    throw new Error(data.detail || "Phiên đăng nhập đã hết hạn.");
  }
  if (!res.ok) throw new Error(data.detail || `Lỗi HTTP ${res.status}`);
  return data;
}

const run = async (fn, okMsg) => {
  try { await fn(); if (okMsg) showNotice(okMsg); }
  catch (err) { alert(err.message); }
};

// 1. Đăng nhập / Đăng ký / Quên mật khẩu
function showAuthMode(mode) {
  setAuthAlert("");
  ["loginForm", "registerForm", "forgotSection"].forEach((id, i) => $(id).classList.toggle("hidden", ["login", "register", "forgot"][i] !== mode));
  const titles = {
    login: ["Đăng nhập hệ thống", "Order Management - Quản lý đơn hàng"],
    register: ["Đăng ký tài khoản", "Tạo tài khoản mới"],
    forgot: ["Quên mật khẩu", "Nhập tên đăng nhập hoặc email để lấy mã OTP"],
  };
  [$("authTitle").textContent, $("authSub").textContent] = titles[mode];
}

function fillAdminDemo() { $("loginIdent").value = "admin"; $("loginPass").value = "admin123"; }

async function onLogin(e) {
  e.preventDefault();
  try {
    const r = await callApi("/api/auth/login", "POST", { identifier: val("loginIdent"), password: $("loginPass").value });
    openDashboard(r.access_token, r.user);
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onRegister(e) {
  e.preventDefault();
  try {
    const r = await callApi("/api/auth/register", "POST", { full_name: val("regFullName"), username: val("regUsername"), email: val("regEmail"), password: $("regPass").value });
    openDashboard(r.access_token, r.user);
    showNotice("Đăng ký thành công.");
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onForgotStep1(e) {
  e.preventDefault();
  try {
    const r = await callApi("/api/auth/forgot-password", "POST", { identifier: val("forgotIdent") });
    $("forgotStep2").classList.remove("hidden");
    $("resetOtp").value = r.demo_otp || "";
    const extra = r.demo_otp ? `<br>Mã OTP (demo): <strong>${esc(r.demo_otp)}</strong>` : "<br>Vui lòng kiểm tra hộp thư đến (hoặc mục Spam) để lấy mã 6 số.";
    setAuthAlert("info", `${esc(r.message)}${extra}`);
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onResetPassword(e) {
  e.preventDefault();
  try {
    const r = await callApi("/api/auth/reset-password", "POST", { identifier: val("forgotIdent"), otp_code: val("resetOtp"), new_password: $("resetNewPass").value });
    $("forgotStep2").classList.add("hidden");
    $("resetNewPass").value = "";
    showAuthMode("login");
    setAuthAlert("ok", esc(r.message));
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

function openDashboard(accessToken, user) {
  token = accessToken;
  localStorage.setItem("order_auth_token", accessToken);
  $("sideUserName").textContent = user.full_name;
  $("sideUserMeta").textContent = `${user.username} (${user.role})`;
  $("authPage").classList.add("hidden");
  $("dashboardPage").classList.remove("hidden");
  openTab("overview");
}

function doLogout(silent) {
  token = "";
  localStorage.removeItem("order_auth_token");
  $("dashboardPage").classList.add("hidden");
  $("authPage").classList.remove("hidden");
  showAuthMode("login");
  if (!silent) setAuthAlert("info", "Bạn đã đăng xuất.");
}

// Chuyển đổi 9 mục menu
const TABS = {
  overview: ["tabOverview", "menuOverview", "Tổng quan", () => loadStats()],
  orders: ["tabOrders", "menuOrders", "Đơn hàng", () => loadOrders()],
  customers: ["tabCustomers", "menuCustomers", "Khách hàng", () => loadCustomers()],
  products: ["tabProducts", "menuProducts", "Sản phẩm", () => loadProducts()],
  warehouse: ["tabWarehouse", "menuWarehouse", "Kho hàng", () => loadWarehouse()],
  assistant: ["tabAssistant", "menuAssistant", "Trợ lý kinh doanh", null],
  predict: ["tabPredict", "menuPredict", "Dự đoán ưu tiên", null],
  eval: ["tabEval", "menuEval", "Đánh giá mô hình", () => loadEvaluation()],
  emails: ["tabEmails", "menuEmails", "Lịch sử email", () => loadEmails()],
};

function openTab(tab) {
  currentTab = tab;
  for (const [k, [sec, btn, title, loader]] of Object.entries(TABS)) {
    $(sec).classList.toggle("hidden", k !== tab);
    $(btn).classList.toggle("active", k === tab);
    if (k === tab) { $("pageTitle").textContent = title; if (loader) loader(); }
  }
}

const refreshCurrentTab = () => { TABS[currentTab]?.[3]?.(); showNotice("Đã tải lại dữ liệu."); };

// 2. Tổng quan & Biểu đồ
function makeChart(key, id, cfg) {
  if (typeof Chart === "undefined") return;
  if (charts[key]) charts[key].destroy();
  charts[key] = new Chart($(id), cfg);
}

async function loadStats() {
  try {
    const s = await callApi("/api/orders/stats");
    $("stTotal").textContent = s.total_orders.toLocaleString("vi-VN");
    $("stHigh").textContent = s.by_priority.High.toLocaleString("vi-VN");
    $("stHighPct").textContent = `${s.high_priority_rate}% tổng đơn`;
    $("stMed").textContent = s.by_priority.Medium.toLocaleString("vi-VN");
    $("stLow").textContent = s.by_priority.Low.toLocaleString("vi-VN");
    $("stDone").textContent = `${s.completion_rate}%`;
    $("stDoneCount").textContent = `${s.by_status.Completed} đơn xong`;

    setRows("topCustomerTable", s.top_customers, 3, (c, i) => `<tr><td>${i + 1}</td><td>${esc(c.customer_name)}</td><td><strong>${c.count}</strong></td></tr>`);

    const axis = { ticks: { color: "#aeb7c6" }, grid: { color: "#2b313e" } };
    const leg = { position: "bottom", labels: { color: "#cfd6e3" } };
    makeChart("pri", "chartPriority", {
      type: "doughnut",
      data: { labels: ["High", "Medium", "Low"], datasets: [{ data: [s.by_priority.High, s.by_priority.Medium, s.by_priority.Low], backgroundColor: ["#dc4c4c", "#d99b26", "#2e9e64"], borderColor: "#1e222b", borderWidth: 2 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: leg } },
    });
    makeChart("st", "chartStatus", {
      type: "bar",
      data: { labels: ["Pending", "Processing", "Completed", "Cancelled"], datasets: [{ data: [s.by_status.Pending, s.by_status.Processing, s.by_status.Completed, s.by_status.Cancelled], backgroundColor: ["#d99b26", "#4c78d5", "#2e9e64", "#6b7280"] }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: axis, y: { ...axis, beginAtZero: true } } },
    });
    makeChart("mon", "chartMonthly", {
      type: "line",
      data: {
        labels: s.monthly_trend.map((x) => x.month),
        datasets: [
          { label: "Tổng đơn", data: s.monthly_trend.map((x) => x.total), borderColor: "#6384f5", backgroundColor: "rgba(99,132,245,0.12)", fill: true, tension: 0.2 },
          { label: "Đơn High", data: s.monthly_trend.map((x) => x.High), borderColor: "#ef5350", tension: 0.2 },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: leg }, scales: { x: axis, y: { ...axis, beginAtZero: true } } },
    });
  } catch (err) { showNotice("Lỗi tải thống kê: " + err.message); }
}

// 3. Đơn hàng
const onSearchInput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(applyFilter, 260); };
const applyFilter = () => { page = 1; loadOrders(); };
const changeLimit = () => { limit = parseInt($("pageLimit").value, 10) || 20; applyFilter(); };
const movePage = (d) => { page += d; loadOrders(); };

function resetFilter() {
  ["qSearch", "fPriority", "fStatus", "fFrom", "fTo"].forEach((id) => ($(id).value = ""));
  $("fSort").value = "id_asc";
  applyFilter();
}

async function loadOrders() {
  try {
    const q = qs({ skip: (page - 1) * limit, limit, sort: $("fSort").value, search: val("qSearch"), priority: $("fPriority").value, status: $("fStatus").value, date_from: $("fFrom").value, date_to: $("fTo").value });
    const data = await callApi(`/api/orders?${q}`);
    total = data.total;
    orderList = data.items;
    setRows("orderTableBody", orderList, 7, (o) => `<tr>
      <td>#${o.order_id}</td>
      <td><strong>${esc(o.customer_name)}</strong></td>
      <td>${esc(o.product_description)}</td>
      <td><span class="tag tag-${esc(o.priority)}">${esc(o.priority)}</span></td>
      <td><span class="st-${esc(o.status)}">${esc(o.status)}</span></td>
      <td class="muted" style="white-space:nowrap;">${fmtDate(o.created_at)}</td>
      <td style="white-space:nowrap;">
        <button class="btn btn-sm" onclick="openDetail(${o.order_id})">Xem</button>
        <button class="btn btn-sm" onclick="editOrder(${o.order_id})">Sửa</button>
        <button class="btn btn-red btn-sm" onclick="deleteOrder(${o.order_id})">Xóa</button>
      </td></tr>`, "Không có đơn hàng nào.");
    const pages = Math.max(1, Math.ceil(total / limit));
    $("orderCountText").textContent = `Tổng: ${total.toLocaleString("vi-VN")} đơn`;
    $("pageStatus").textContent = `Trang ${page} / ${pages}`;
    $("btnPrev").disabled = page <= 1;
    $("btnNext").disabled = page >= pages;
  } catch (err) { $("orderTableBody").innerHTML = `<tr><td colspan="7" class="text-high">${esc(err.message)}</td></tr>`; }
}

function onSaveOrder(e) {
  e.preventDefault();
  const id = $("editId").value, pri = $("inPriority").value;
  const body = { customer_name: val("inCustomer"), product_description: val("inDesc"), status: $("inStatus").value };
  if (pri !== "AUTO") body.priority = pri;
  else if (!id) body.auto_predict = true;

  run(async () => {
    if (id) {
      await callApi(`/api/orders/${id}`, "PUT", body);
      showNotice(`Đã cập nhật đơn #${id}`);
    } else {
      const c = await callApi("/api/orders", "POST", body);
      showNotice(c.ml_prediction ? `Đã thêm đơn #${c.order_id} (ML: ${c.priority} - ${c.ml_prediction.confidence}%)` : `Đã thêm đơn #${c.order_id}`);
    }
    resetOrderForm();
    loadOrders();
  });
}

function editOrder(id) {
  const o = orderList.find((x) => x.order_id === id);
  if (!o) return;
  $("orderFormTitle").textContent = `Cập nhật đơn #${o.order_id}`;
  $("editId").value = o.order_id;
  $("inCustomer").value = o.customer_name;
  $("inDesc").value = o.product_description;
  $("inPriority").value = o.priority;
  $("inStatus").value = o.status;
  $("btnCancelEdit").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetOrderForm() {
  $("orderForm").reset();
  $("editId").value = "";
  $("inPriority").value = "AUTO";
  $("orderFormTitle").textContent = "Thêm đơn hàng mới";
  $("btnCancelEdit").classList.add("hidden");
}

const deleteOrder = (id) => confirm(`Xóa đơn hàng #${id}?`) && run(async () => { await callApi(`/api/orders/${id}`, "DELETE"); loadOrders(); }, `Đã xóa đơn #${id}`);
const onSeedCsv = () => confirm("Nạp lại dữ liệu mẫu từ CSV?") && run(async () => { const r = await callApi("/api/orders/seed?limit=1230&reset=true", "POST"); showNotice(r.message); applyFilter(); });

function openDetail(id) {
  run(async () => {
    const d = await callApi(`/api/orders/${id}`), ml = d.ml_analysis;
    const kws = ml.matched_keywords.length ? ml.matched_keywords.map((k) => `<span class="kw-item">${esc(k)}</span>`).join("") : "Không có";
    showModal(`Chi tiết đơn #${d.order_id}`, `
      <p><strong>Khách hàng:</strong> ${esc(d.customer_name)}</p>
      <p><strong>Mô tả:</strong> ${esc(d.product_description)}</p>
      <p><strong>Priority:</strong> <span class="tag tag-${esc(d.priority)}">${esc(d.priority)}</span> | <strong>Status:</strong> <span class="st-${esc(d.status)}">${esc(d.status)}</span></p>
      <p><strong>Ngày tạo:</strong> ${fmtDate(d.created_at)}</p>
      <hr style="margin:10px 0;border:none;border-top:1px solid #2e3442;" />
      <p><strong>Model 1 dự đoán:</strong> <span class="tag tag-${esc(ml.predicted_priority)}">${esc(ml.predicted_priority)}</span> (${ml.confidence}% - ${esc(ml.reliability)})</p>
      <p><strong>Từ khóa:</strong> ${kws}</p>
      <div class="note-box"><strong>Đánh giá:</strong> ${esc(ml.evaluation_note)}</div>
      <ul class="rec-list">${ml.recommendations.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`);
  });
}

// 4. Khách hàng
async function loadCustomers() {
  try {
    const d = await callApi(`/api/customers?${qs({ search: val("cuSearch"), group: $("cuGroup").value })}`);
    $("cuTotal").textContent = d.total;
    $("cuVip").textContent = d.vip_count;
    $("cuB2b").textContent = d.b2b_count;
    $("cuRetail").textContent = Math.max(0, d.total - d.vip_count - d.b2b_count);
    setRows("customerTableBody", d.items, 8, (c) => {
      const cls = c.group === "VIP" ? "tag-High" : c.group === "Doanh nghiệp" ? "tag-info" : "tag-Low";
      return `<tr>
        <td><strong>${esc(c.customer_name)}</strong></td>
        <td><span class="tag ${cls}">${esc(c.group)}</span></td>
        <td><strong>${c.total_orders}</strong></td>
        <td class="text-high">${c.high_orders}</td>
        <td class="text-low">${c.completed_orders}</td>
        <td class="text-med">${c.pending_orders}</td>
        <td class="muted">${fmtDate(c.last_order_at)}</td>
        <td><button class="btn btn-sm" onclick="filterByCust('${esc(c.customer_name).replace(/'/g, "\\'")}')">Xem đơn</button></td></tr>`;
    });
  } catch (err) { showNotice("Lỗi tải khách hàng: " + err.message); }
}

const filterByCust = (name) => { resetFilter(); $("qSearch").value = name; openTab("orders"); };

// 5. Sản phẩm & 6. Kho hàng
const stockTag = (st) => `<span class="tag ${st === "Hết hàng" ? "tag-out" : st === "Sắp hết" ? "tag-low" : "tag-ok"}">${esc(st)}</span>`;

async function loadProducts() {
  try {
    const d = await callApi(`/api/products?${qs({ search: val("prSearch"), category: $("prCat").value, stock_status: $("prState").value })}`);
    productList = d.items;
    const cur = $("prCat").value;
    $("prCat").innerHTML = '<option value="">Tất cả danh mục</option>' + d.categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    $("prCat").value = cur;
    setRows("productTableBody", d.items, 8, (p) => `<tr>
      <td><strong>${esc(p.sku)}</strong></td><td>${esc(p.name)}</td><td>${esc(p.category)}</td>
      <td>${fmtMoney(p.price)}</td><td>${p.order_count}</td><td><strong>${p.stock}</strong></td><td>${stockTag(p.stock_status)}</td>
      <td style="white-space:nowrap;">
        <button class="btn btn-sm" onclick="editProduct(${p.product_id})">Sửa</button>
        <button class="btn btn-red btn-sm" onclick="deleteProduct(${p.product_id})">Xóa</button>
      </td></tr>`);
  } catch (err) { showNotice("Lỗi tải sản phẩm: " + err.message); }
}

function onSaveProduct(e) {
  e.preventDefault();
  const id = $("editProdId").value;
  const body = { sku: val("pSku"), name: val("pName"), category: val("pCat") || "Thiết bị văn phòng", price: +$("pPrice").value || 0, stock: +$("pStock").value || 0, min_stock: +$("pMinStock").value || 0 };
  run(async () => {
    await callApi(id ? `/api/products/${id}` : "/api/products", id ? "PUT" : "POST", body);
    resetProdForm();
    loadProducts();
  }, id ? "Đã cập nhật sản phẩm." : "Đã thêm sản phẩm mới.");
}

function editProduct(id) {
  const p = productList.find((x) => x.product_id === id);
  if (!p) return;
  $("prodFormTitle").textContent = `Cập nhật ${p.sku}`;
  $("editProdId").value = p.product_id;
  $("pSku").value = p.sku; $("pSku").disabled = true;
  $("pName").value = p.name; $("pCat").value = p.category;
  $("pPrice").value = p.price; $("pStock").value = p.stock; $("pMinStock").value = p.min_stock;
  $("btnCancelProd").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetProdForm() {
  $("prodForm").reset(); $("editProdId").value = ""; $("pSku").disabled = false;
  $("prodFormTitle").textContent = "Thêm sản phẩm mới"; $("btnCancelProd").classList.add("hidden");
}

const deleteProduct = (id) => confirm("Xóa sản phẩm này?") && run(async () => { await callApi(`/api/products/${id}`, "DELETE"); loadProducts(); }, "Đã xóa sản phẩm.");

async function loadWarehouse() {
  try {
    const d = await callApi(`/api/products?${qs({ stock_status: $("whFilter").value })}`);
    const s = d.summary;
    $("whSku").textContent = s.total_sku;
    $("whStock").textContent = s.total_stock.toLocaleString("vi-VN");
    $("whLow").textContent = s.low_stock;
    $("whOut").textContent = s.out_stock;
    $("whVal").textContent = "Giá trị tồn: " + fmtMoney(s.inventory_value);
    setRows("warehouseTableBody", d.items, 6, (p) => `<tr>
      <td><strong>${esc(p.sku)}</strong></td><td>${esc(p.name)}</td><td><strong>${p.stock}</strong></td><td>${p.min_stock}</td><td>${stockTag(p.stock_status)}</td>
      <td style="white-space:nowrap;">
        <button class="btn btn-green btn-sm" onclick="adjustStock(${p.product_id},10)">+10 Nhập</button>
        <button class="btn btn-sm" onclick="adjustStock(${p.product_id},1)">+1</button>
        <button class="btn btn-red btn-sm" onclick="adjustStock(${p.product_id},-1)">-1 Xuất</button>
      </td></tr>`);
  } catch (err) { showNotice("Lỗi tải kho: " + err.message); }
}

const adjustStock = (id, delta) => run(async () => {
  const r = await callApi(`/api/products/${id}/stock`, "POST", { delta });
  showNotice(`${r.sku}: tồn kho = ${r.stock} (${r.stock_status})`);
  loadWarehouse();
});

// 7. Trợ lý kinh doanh
function appendChat(role, text) {
  const div = document.createElement("div");
  div.className = `msg msg-${role}`;
  div.textContent = text;
  $("chatLog").appendChild(div);
  $("chatLog").scrollTop = $("chatLog").scrollHeight;
}

async function askQuick(q) {
  appendChat("user", q);
  try { appendChat("bot", (await callApi("/api/assistant/ask", "POST", { question: q })).answer); }
  catch (err) { appendChat("bot", "Lỗi: " + err.message); }
}

function onAskAssistant(e) {
  e.preventDefault();
  const q = val("chatInput");
  if (!q) return;
  $("chatInput").value = "";
  askQuick(q);
}

// 8. Dự đoán ưu tiên & 9. Đánh giá mô hình
function fillSample(type) {
  const s = {
    high: ["KHÁCH VIP - Công ty Đại Nam", "GẤP!!! cần giao ngay 3 laptop Dell trong chiều nay cho kịp sự kiện công ty!"],
    medium: ["Shop Điện máy Thành Công", "Shop cho đặt 8 mực in hp chính hãng nhé, khi nào giao gọi trước 30p, thanh toán COD"],
    low: ["Nguyễn Minh Quân", "ko gap dau shop oi, gom đơn cuối tháng giao chậm cho rẻ 2 bàn phím cơ nhé"],
  };
  [$("mlCustomer").value, $("mlDesc").value] = s[type];
}

function onPredict(e) {
  e.preventDefault();
  run(async () => {
    const r = await callApi("/api/ml/predict", "POST", { customer_name: val("mlCustomer"), product_description: val("mlDesc") });
    lastPredict = r;
    $("mlResult").classList.remove("hidden");
    $("resTag").textContent = r.predicted_priority;
    $("resTag").className = `tag tag-${r.predicted_priority}`;
    $("resConf").textContent = `${r.confidence}%`;
    $("resRel").textContent = r.reliability;
    [["High", "pHigh", "bHigh"], ["Medium", "pMed", "bMed"], ["Low", "pLow", "bLow"]].forEach(([k, t, b]) => {
      $(t).textContent = `${r.probabilities[k]}%`;
      $(b).style.width = `${r.probabilities[k]}%`;
    });
    $("resKeywords").innerHTML = r.matched_keywords.length ? r.matched_keywords.map((k) => `<span class="kw-item">${esc(k)}</span>`).join("") : "Không có từ khóa nổi bật";
    $("resEval").textContent = r.evaluation_note;
    $("resRecs").innerHTML = r.recommendations.map((x) => `<li>${esc(x)}</li>`).join("");
  });
}

const createFromPredict = () => lastPredict && run(async () => {
  const c = await callApi("/api/orders", "POST", { customer_name: val("mlCustomer") || "Khách hàng mới", product_description: val("mlDesc"), priority: lastPredict.predicted_priority, status: lastPredict.suggested_status || "Pending" });
  showNotice(`Đã tạo đơn #${c.order_id} (${c.priority})`);
});

async function loadEvaluation() {
  try {
    const m = await callApi("/api/ml/evaluation");
    $("evalInfo").innerHTML = `<strong>Thuật toán:</strong> ${esc(m.algorithm)} | <strong>Dữ liệu:</strong> ${esc(m.data_source || "orders_dataset.csv")} (${m.total_samples} mẫu - Train: ${m.train_size} / Test: ${m.test_size})`;
    $("evAcc").textContent = `${m.accuracy}%`;
    $("evF1").textContent = `${m.macro_f1}%`;
    $("evVocab").textContent = `${m.vocab_size} từ vựng`;
    const lbs = ["High", "Medium", "Low"];
    setRows("evClassTable", lbs, 5, (l) => { const c = m.per_class[l]; return `<tr><td><span class="tag tag-${l}">${l}</span></td><td>${c.precision}%</td><td>${c.recall}%</td><td><strong>${c.f1_score}%</strong></td><td>${c.support}</td></tr>`; });
    setRows("evCmTable", lbs, 4, (l, r) => `<tr><th>${l}</th>${m.confusion_matrix.matrix[r].map((v, c) => `<td class="${r === c ? "cm-hit" : ""}">${v}</td>`).join("")}</tr>`);
  } catch (err) { showNotice("Lỗi tải đánh giá: " + err.message); }
}

const onRetrain = () => confirm("Huấn luyện lại Model 1 từ Database?") && run(async () => {
  const r = await callApi("/api/ml/retrain?source=database", "POST");
  showNotice(`${r.message} (Accuracy: ${r.metrics.accuracy}%)`);
  loadEvaluation();
});

// 10. Lịch sử email & Modal
async function loadEmails() {
  try {
    const d = await callApi(`/api/emails?${qs({ search: val("emSearch"), status: $("emFilterSt").value })}`);
    emailList = d.items;
    setRows("emailTableBody", d.items, 7, (e) => `<tr>
      <td>#${e.email_id}</td><td>${e.order_id ? "#" + e.order_id : "-"}</td>
      <td><strong>${esc(e.recipient_name)}</strong><br><span class="muted">${esc(e.recipient_email)}</span></td>
      <td>${esc(e.subject)}</td><td><span class="tag ${e.status === "Đã gửi" ? "tag-ok" : e.status === "Gửi lỗi" ? "tag-out" : "tag-low"}">${esc(e.status)}</span></td>
      <td class="muted">${fmtDate(e.created_at)}</td>
      <td style="white-space:nowrap;"><button class="btn btn-sm" onclick="viewEmail(${e.email_id})">Xem</button> <button class="btn btn-red btn-sm" onclick="deleteEmail(${e.email_id})">Xóa</button></td></tr>`, "Chưa có lịch sử email.");
  } catch (err) { showNotice("Lỗi tải email: " + err.message); }
}

function onSendEmail(e) {
  e.preventDefault();
  const oid = parseInt($("emOrderId").value, 10);
  run(async () => {
    const r = await callApi("/api/emails", "POST", { order_id: isNaN(oid) ? null : oid, recipient_name: val("emName"), recipient_email: val("emAddr"), subject: val("emSubj"), body: val("emBody"), status: $("emStatus").value });
    $("emailForm").reset();
    showNotice(r.message || "Đã lưu email.");
    loadEmails();
  });
}

function viewEmail(id) {
  const e = emailList.find((x) => x.email_id === id);
  if (!e) return;
  showModal(e.subject, `<p><strong>Người nhận:</strong> ${esc(e.recipient_name)} (${esc(e.recipient_email)})</p><p><strong>Trạng thái:</strong> ${esc(e.status)} | ${fmtDate(e.created_at)}</p><hr style="margin:10px 0;border:none;border-top:1px solid #2e3442;" /><div>${esc(e.body)}</div>`);
}

const deleteEmail = (id) => confirm(`Xóa email #${id}?`) && run(async () => { await callApi(`/api/emails/${id}`, "DELETE"); loadEmails(); }, "Đã xóa email.");
const showModal = (title, html) => { $("modalTitle").textContent = title; $("modalBody").innerHTML = html; $("detailModal").classList.remove("hidden"); };
const closeModal = () => $("detailModal").classList.add("hidden");

(async function init() {
  if (!token) return;
  try { openDashboard(token, (await callApi("/api/auth/me")).user); }
  catch { doLogout(true); }
})();

const $ = (id) => document.getElementById(id);
let token = localStorage.getItem("order_auth_token") || "";
let currentTab = "overview", page = 1, limit = 20, total = 0;
let orderList = [], productList = [], emailList = [], searchTimer = null, lastPredict = null;
const charts = {};

const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const fmtMoney = (n) => Number(n || 0).toLocaleString("vi-VN") + " đ";
const fmtDate = (d) => (d ? new Date(d).toLocaleString("vi-VN") : "-");

function showNotice(msg) {
  const el = $("notice");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

function setAuthAlert(type, html = "") {
  const box = $("authAlert");
  box.className = type ? `alert alert-${type}` : "alert hidden";
  box.innerHTML = html;
}

async function callApi(url, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(url, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    doLogout(true);
    throw new Error(data.detail || "Phiên đăng nhập đã hết hạn.");
  }
  if (!res.ok) throw new Error(data.detail || `Lỗi HTTP ${res.status}`);
  return data;
}

// 1. Auth
function showAuthMode(mode) {
  setAuthAlert("");
  $("loginForm").classList.toggle("hidden", mode !== "login");
  $("registerForm").classList.toggle("hidden", mode !== "register");
  $("forgotSection").classList.toggle("hidden", mode !== "forgot");
  const titles = {
    login: ["Đăng nhập hệ thống", "Order Management - Quản lý đơn hàng"],
    register: ["Đăng ký tài khoản", "Tạo tài khoản mới để sử dụng web"],
    forgot: ["Quên mật khẩu", "Nhập tên đăng nhập hoặc email để lấy OTP"],
  };
  [$("authTitle").textContent, $("authSub").textContent] = titles[mode];
}

function fillAdminDemo() {
  $("loginIdent").value = "admin";
  $("loginPass").value = "admin123";
}

async function onLogin(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/login", { method: "POST", body: JSON.stringify({ identifier: $("loginIdent").value.trim(), password: $("loginPass").value }) });
    openDashboard(r.access_token, r.user);
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onRegister(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/register", { method: "POST", body: JSON.stringify({ full_name: $("regFullName").value.trim(), username: $("regUsername").value.trim(), email: $("regEmail").value.trim(), password: $("regPass").value }) });
    openDashboard(r.access_token, r.user);
    showNotice("Đăng ký thành công.");
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onForgotStep1(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/forgot-password", { method: "POST", body: JSON.stringify({ identifier: $("forgotIdent").value.trim() }) });
    $("forgotStep2").classList.remove("hidden");
    $("resetOtp").value = r.demo_otp || "";
    setAuthAlert("info", `${esc(r.message)}<br>Mã OTP (demo): <strong>${esc(r.demo_otp)}</strong>`);
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onResetPassword(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/reset-password", { method: "POST", body: JSON.stringify({ identifier: $("forgotIdent").value.trim(), otp_code: $("resetOtp").value.trim(), new_password: $("resetNewPass").value }) });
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

const TAB_MAP = {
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
  for (const [k, [sec, btn, title, loader]] of Object.entries(TAB_MAP)) {
    $(sec).classList.toggle("hidden", k !== tab);
    $(btn).classList.toggle("active", k === tab);
    if (k === tab) {
      $("pageTitle").textContent = title;
      if (loader) loader();
    }
  }
}

function refreshCurrentTab() {
  const loader = TAB_MAP[currentTab]?.[3];
  if (loader) loader();
  showNotice("Đã tải lại dữ liệu.");
}

// 2. Tong quan & Bieu do (Dark Mode)
function makeChart(key, canvasId, cfg) {
  if (typeof Chart === "undefined") return;
  if (charts[key]) charts[key].destroy();
  charts[key] = new Chart($(canvasId), cfg);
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

    $("topCustomerTable").innerHTML = s.top_customers.length
      ? s.top_customers.map((c, i) => `<tr><td>${i + 1}</td><td>${esc(c.customer_name)}</td><td><strong>${c.count}</strong></td></tr>`).join("")
      : '<tr><td colspan="3" style="text-align:center;">Chưa có dữ liệu</td></tr>';

    const axisDark = { ticks: { color: "#aeb7c6" }, grid: { color: "#2b313e" } };
    const legDark = { labels: { color: "#cfd6e3" } };
    makeChart("priority", "chartPriority", {
      type: "doughnut",
      data: { labels: ["High", "Medium", "Low"], datasets: [{ data: [s.by_priority.High, s.by_priority.Medium, s.by_priority.Low], backgroundColor: ["#dc4c4c", "#d99b26", "#2e9e64"], borderColor: "#1e222b", borderWidth: 2 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom", ...legDark } } },
    });
    makeChart("status", "chartStatus", {
      type: "bar",
      data: { labels: ["Pending", "Processing", "Completed", "Cancelled"], datasets: [{ label: "Số đơn", data: [s.by_status.Pending, s.by_status.Processing, s.by_status.Completed, s.by_status.Cancelled], backgroundColor: ["#d99b26", "#4c78d5", "#2e9e64", "#6b7280"] }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: axisDark, y: { ...axisDark, beginAtZero: true } } },
    });
    makeChart("monthly", "chartMonthly", {
      type: "line",
      data: {
        labels: s.monthly_trend.map((x) => x.month),
        datasets: [
          { label: "Tổng đơn", data: s.monthly_trend.map((x) => x.total), borderColor: "#6384f5", backgroundColor: "rgba(99,132,245,0.12)", fill: true, tension: 0.2 },
          { label: "Đơn High", data: s.monthly_trend.map((x) => x.High), borderColor: "#ef5350", tension: 0.2 },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom", ...legDark } }, scales: { x: axisDark, y: { ...axisDark, beginAtZero: true } } },
    });
  } catch (err) { showNotice("Lỗi tải thống kê: " + err.message); }
}

// 3. Don hang
const onSearchInput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(applyFilter, 260); };
const applyFilter = () => { page = 1; loadOrders(); };
const changeLimit = () => { limit = parseInt($("pageLimit").value, 10) || 20; page = 1; loadOrders(); };
const movePage = (step) => { page += step; loadOrders(); };

function resetFilter() {
  ["qSearch", "fPriority", "fStatus", "fFrom", "fTo"].forEach((id) => ($(id).value = ""));
  $("fSort").value = "id_asc";
  applyFilter();
}

async function loadOrders() {
  try {
    const qs = new URLSearchParams({ skip: (page - 1) * limit, limit, sort: $("fSort").value });
    const fields = { search: $("qSearch").value.trim(), priority: $("fPriority").value, status: $("fStatus").value, date_from: $("fFrom").value, date_to: $("fTo").value };
    Object.entries(fields).forEach(([k, v]) => { if (v) qs.set(k, v); });
    const data = await callApi(`/api/orders?${qs}`);
    total = data.total;
    orderList = data.items;
    renderOrders();
  } catch (err) {
    $("orderTableBody").innerHTML = `<tr><td colspan="7" style="text-align:center;color:#f87171;">${esc(err.message)}</td></tr>`;
  }
}

function renderOrders() {
  $("orderTableBody").innerHTML = orderList.length
    ? orderList.map((o) => `<tr>
        <td>#${o.order_id}</td>
        <td><strong>${esc(o.customer_name)}</strong></td>
        <td>${esc(o.product_description)}</td>
        <td><span class="tag tag-${esc(o.priority)}">${esc(o.priority)}</span></td>
        <td><span class="st-${esc(o.status)}">${esc(o.status)}</span></td>
        <td style="white-space:nowrap;font-size:12px;color:#9aa3b2;">${fmtDate(o.created_at)}</td>
        <td style="white-space:nowrap;">
          <button class="btn btn-sm" onclick="openDetail(${o.order_id})">Xem</button>
          <button class="btn btn-sm" onclick="editOrder(${o.order_id})">Sửa</button>
          <button class="btn btn-red btn-sm" onclick="deleteOrder(${o.order_id})">Xóa</button>
        </td></tr>`).join("")
    : '<tr><td colspan="7" style="text-align:center;color:#8f98aa;">Không có đơn hàng nào.</td></tr>';

  const pages = Math.max(1, Math.ceil(total / limit));
  $("orderCountText").textContent = `Tổng: ${total.toLocaleString("vi-VN")} đơn`;
  $("pageStatus").textContent = `Trang ${page} / ${pages}`;
  $("btnPrev").disabled = page <= 1;
  $("btnNext").disabled = page >= pages;
}

async function onSaveOrder(e) {
  e.preventDefault();
  const id = $("editId").value, pri = $("inPriority").value;
  const body = { customer_name: $("inCustomer").value.trim(), product_description: $("inDesc").value.trim(), status: $("inStatus").value };
  if (id) { if (pri !== "AUTO") body.priority = pri; }
  else { body.auto_predict = pri === "AUTO"; if (pri !== "AUTO") body.priority = pri; }
  try {
    if (id) {
      await callApi(`/api/orders/${id}`, { method: "PUT", body: JSON.stringify(body) });
      showNotice(`Đã cập nhật đơn #${id}`);
    } else {
      const c = await callApi("/api/orders", { method: "POST", body: JSON.stringify(body) });
      showNotice(c.ml_prediction ? `Đã thêm đơn #${c.order_id} (ML: ${c.priority} - ${c.ml_prediction.confidence}%)` : `Đã thêm đơn #${c.order_id}`);
    }
    resetOrderForm();
    loadOrders();
  } catch (err) { alert(err.message); }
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

async function deleteOrder(id) {
  if (!confirm(`Xóa đơn hàng #${id}?`)) return;
  try {
    await callApi(`/api/orders/${id}`, { method: "DELETE" });
    showNotice(`Đã xóa đơn #${id}`);
    loadOrders();
  } catch (err) { alert(err.message); }
}

async function openDetail(id) {
  try {
    const d = await callApi(`/api/orders/${id}`), ml = d.ml_analysis;
    $("modalTitle").textContent = `Chi tiết đơn hàng #${d.order_id}`;
    const kws = ml.matched_keywords.length ? ml.matched_keywords.map((k) => `<span class="kw-item">${esc(k)}</span>`).join("") : "Không có";
    $("modalBody").innerHTML = `
      <p><strong>Khách hàng:</strong> ${esc(d.customer_name)}</p>
      <p style="margin-top:4px;"><strong>Mô tả:</strong> ${esc(d.product_description)}</p>
      <p style="margin-top:6px;"><strong>Priority:</strong> <span class="tag tag-${esc(d.priority)}">${esc(d.priority)}</span> &nbsp; <strong>Trạng thái:</strong> <span class="st-${esc(d.status)}">${esc(d.status)}</span></p>
      <p style="margin-top:4px;"><strong>Ngày tạo:</strong> ${fmtDate(d.created_at)}</p>
      <hr style="margin:12px 0;border:none;border-top:1px solid #2e3442;" />
      <div class="sub-heading" style="margin-top:0;">Phân tích từ Model 1</div>
      <p><strong>Dự đoán:</strong> <span class="tag tag-${esc(ml.predicted_priority)}">${esc(ml.predicted_priority)}</span> (${ml.confidence}% - ${esc(ml.reliability)})</p>
      <p style="margin-top:6px;"><strong>Từ khóa:</strong> ${kws}</p>
      <div class="note-box"><strong>Đánh giá:</strong> ${esc(ml.evaluation_note)}</div>
      <p style="margin-top:8px;"><strong>Gợi ý xử lý:</strong></p>
      <ul class="rec-list">${ml.recommendations.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`;
    $("detailModal").classList.remove("hidden");
  } catch (err) { alert(err.message); }
}

async function onSeedCsv() {
  if (!confirm("Nạp lại dữ liệu mẫu từ CSV?")) return;
  try {
    const r = await callApi("/api/orders/seed?limit=1230&reset=true", { method: "POST" });
    showNotice(r.message);
    page = 1;
    loadOrders();
  } catch (err) { alert(err.message); }
}

// 4. Khach hang
async function loadCustomers() {
  try {
    const qs = new URLSearchParams();
    if ($("cuSearch").value.trim()) qs.set("search", $("cuSearch").value.trim());
    if ($("cuGroup").value) qs.set("group", $("cuGroup").value);
    const d = await callApi(`/api/customers?${qs}`);
    $("cuTotal").textContent = d.total;
    $("cuVip").textContent = d.vip_count;
    $("cuB2b").textContent = d.b2b_count;
    $("cuRetail").textContent = Math.max(0, d.total - d.vip_count - d.b2b_count);

    $("customerTableBody").innerHTML = d.items.length
      ? d.items.map((c) => {
          const cls = c.group === "VIP" ? "tag-High" : c.group === "Doanh nghiệp" ? "tag-info" : "tag-Low";
          return `<tr>
            <td><strong>${esc(c.customer_name)}</strong></td>
            <td><span class="tag ${cls}">${esc(c.group)}</span></td>
            <td><strong>${c.total_orders}</strong></td>
            <td class="text-high">${c.high_orders}</td>
            <td class="text-low">${c.completed_orders}</td>
            <td class="text-med">${c.pending_orders}</td>
            <td style="font-size:12px;color:#9aa3b2;">${fmtDate(c.last_order_at)}</td>
            <td><button class="btn btn-sm" onclick="filterOrdersByCustomer('${esc(c.customer_name).replace(/'/g, "\\'")}')">Xem đơn</button></td>
          </tr>`;
        }).join("")
      : '<tr><td colspan="8" style="text-align:center;">Không tìm thấy khách hàng.</td></tr>';
  } catch (err) { showNotice("Lỗi tải khách hàng: " + err.message); }
}

function filterOrdersByCustomer(name) {
  resetFilter();
  $("qSearch").value = name;
  openTab("orders");
}

// 5. San pham & 6. Kho hang
function stockTag(st) {
  const cls = st === "Hết hàng" ? "tag-out" : st === "Sắp hết" ? "tag-low" : "tag-ok";
  return `<span class="tag ${cls}">${esc(st)}</span>`;
}

async function loadProducts() {
  try {
    const qs = new URLSearchParams();
    if ($("prSearch").value.trim()) qs.set("search", $("prSearch").value.trim());
    if ($("prCat").value) qs.set("category", $("prCat").value);
    if ($("prState").value) qs.set("stock_status", $("prState").value);
    const d = await callApi(`/api/products?${qs}`);
    productList = d.items;

    const catSel = $("prCat"), curCat = catSel.value;
    catSel.innerHTML = '<option value="">Tất cả danh mục</option>' + d.categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    catSel.value = curCat;

    $("productTableBody").innerHTML = d.items.length
      ? d.items.map((p) => `<tr>
          <td><strong>${esc(p.sku)}</strong></td>
          <td>${esc(p.name)}</td>
          <td>${esc(p.category)}</td>
          <td>${fmtMoney(p.price)}</td>
          <td>${p.order_count}</td>
          <td><strong>${p.stock}</strong></td>
          <td>${stockTag(p.stock_status)}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-sm" onclick="editProduct(${p.product_id})">Sửa</button>
            <button class="btn btn-red btn-sm" onclick="deleteProduct(${p.product_id})">Xóa</button>
          </td></tr>`).join("")
      : '<tr><td colspan="8" style="text-align:center;">Không có sản phẩm nào.</td></tr>';
  } catch (err) { showNotice("Lỗi tải sản phẩm: " + err.message); }
}

async function onSaveProduct(e) {
  e.preventDefault();
  const id = $("editProdId").value;
  const body = {
    sku: $("pSku").value.trim(), name: $("pName").value.trim(), category: $("pCat").value.trim() || "Thiết bị văn phòng",
    price: parseInt($("pPrice").value, 10) || 0, stock: parseInt($("pStock").value, 10) || 0, min_stock: parseInt($("pMinStock").value, 10) || 0,
  };
  try {
    if (id) {
      await callApi(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(body) });
      showNotice("Đã cập nhật sản phẩm.");
    } else {
      await callApi("/api/products", { method: "POST", body: JSON.stringify(body) });
      showNotice("Đã thêm sản phẩm mới.");
    }
    resetProdForm();
    loadProducts();
  } catch (err) { alert(err.message); }
}

function editProduct(id) {
  const p = productList.find((x) => x.product_id === id);
  if (!p) return;
  $("prodFormTitle").textContent = `Cập nhật sản phẩm ${p.sku}`;
  $("editProdId").value = p.product_id;
  $("pSku").value = p.sku;
  $("pSku").disabled = true;
  $("pName").value = p.name;
  $("pCat").value = p.category;
  $("pPrice").value = p.price;
  $("pStock").value = p.stock;
  $("pMinStock").value = p.min_stock;
  $("btnCancelProd").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetProdForm() {
  $("prodForm").reset();
  $("editProdId").value = "";
  $("pSku").disabled = false;
  $("prodFormTitle").textContent = "Thêm sản phẩm mới";
  $("btnCancelProd").classList.add("hidden");
}

async function deleteProduct(id) {
  if (!confirm("Xóa sản phẩm này?")) return;
  try {
    await callApi(`/api/products/${id}`, { method: "DELETE" });
    showNotice("Đã xóa sản phẩm.");
    loadProducts();
  } catch (err) { alert(err.message); }
}

async function loadWarehouse() {
  try {
    const qs = new URLSearchParams();
    if ($("whFilter").value) qs.set("stock_status", $("whFilter").value);
    const d = await callApi(`/api/products?${qs}`);
    const s = d.summary;
    $("whSku").textContent = s.total_sku;
    $("whStock").textContent = s.total_stock.toLocaleString("vi-VN");
    $("whLow").textContent = s.low_stock;
    $("whOut").textContent = s.out_stock;
    $("whVal").textContent = "Giá trị tồn: " + fmtMoney(s.inventory_value);

    $("warehouseTableBody").innerHTML = d.items.length
      ? d.items.map((p) => `<tr>
          <td><strong>${esc(p.sku)}</strong></td>
          <td>${esc(p.name)}</td>
          <td><strong>${p.stock}</strong></td>
          <td>${p.min_stock}</td>
          <td>${stockTag(p.stock_status)}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-green btn-sm" onclick="adjustStock(${p.product_id}, 10)">+10 Nhập</button>
            <button class="btn btn-sm" onclick="adjustStock(${p.product_id}, 1)">+1</button>
            <button class="btn btn-red btn-sm" onclick="adjustStock(${p.product_id}, -1)">-1 Xuất</button>
          </td></tr>`).join("")
      : '<tr><td colspan="6" style="text-align:center;">Không có mặt hàng khớp bộ lọc.</td></tr>';
  } catch (err) { showNotice("Lỗi tải kho hàng: " + err.message); }
}

async function adjustStock(id, delta) {
  try {
    const r = await callApi(`/api/products/${id}/stock`, { method: "POST", body: JSON.stringify({ delta }) });
    showNotice(`${r.sku}: tồn kho hiện tại = ${r.stock} (${r.stock_status})`);
    loadWarehouse();
  } catch (err) { alert(err.message); }
}

// 7. Tro ly kinh doanh
function appendChat(role, text) {
  const div = document.createElement("div");
  div.className = "msg " + (role === "user" ? "msg-user" : "msg-bot");
  div.textContent = text;
  const log = $("chatLog");
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

async function sendQuestion(q) {
  appendChat("user", q);
  try {
    const r = await callApi("/api/assistant/ask", { method: "POST", body: JSON.stringify({ question: q }) });
    appendChat("bot", r.answer);
  } catch (err) { appendChat("bot", "Lỗi: " + err.message); }
}

function askQuick(q) { sendQuestion(q); }

function onAskAssistant(e) {
  e.preventDefault();
  const q = $("chatInput").value.trim();
  if (!q) return;
  $("chatInput").value = "";
  sendQuestion(q);
}

// 8. Du doan uu tien & 9. Danh gia mo hinh
function fillSample(type) {
  const samples = {
    high: ["KHÁCH VIP - Công ty Đại Nam", "GẤP!!! cần giao ngay 3 laptop Dell trong chiều nay cho kịp sự kiện công ty!"],
    medium: ["Shop Điện máy Thành Công", "Shop cho đặt 8 mực in hp chính hãng nhé, khi nào giao gọi trước 30p, thanh toán COD"],
    low: ["Nguyễn Minh Quân", "ko gap dau shop oi, gom đơn cuối tháng giao chậm cho rẻ 2 bàn phím cơ nhé"],
  };
  [$("mlCustomer").value, $("mlDesc").value] = samples[type];
}

async function onPredict(e) {
  e.preventDefault();
  try {
    const r = await callApi("/api/ml/predict", { method: "POST", body: JSON.stringify({ customer_name: $("mlCustomer").value.trim(), product_description: $("mlDesc").value.trim() }) });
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
  } catch (err) { alert(err.message); }
}

async function createFromPredict() {
  if (!lastPredict) return;
  try {
    const c = await callApi("/api/orders", { method: "POST", body: JSON.stringify({ customer_name: $("mlCustomer").value.trim() || "Khách hàng mới", product_description: $("mlDesc").value.trim(), priority: lastPredict.predicted_priority, status: lastPredict.suggested_status || "Pending" }) });
    showNotice(`Đã tạo đơn #${c.order_id} (${c.priority})`);
  } catch (err) { alert(err.message); }
}

async function loadEvaluation() {
  try {
    const m = await callApi("/api/ml/evaluation");
    $("evalInfo").innerHTML = `<strong>Thuật toán:</strong> ${esc(m.algorithm)} | <strong>Dữ liệu:</strong> ${esc(m.data_source || "orders_dataset.csv")} (${m.total_samples} mẫu - Train: ${m.train_size} / Test: ${m.test_size})`;
    $("evAcc").textContent = `${m.accuracy}%`;
    $("evF1").textContent = `${m.macro_f1}%`;
    $("evVocab").textContent = `${m.vocab_size} từ vựng`;
    const labels = ["High", "Medium", "Low"];
    $("evClassTable").innerHTML = labels.map((l) => {
      const c = m.per_class[l];
      return `<tr><td><span class="tag tag-${l}">${l}</span></td><td>${c.precision}%</td><td>${c.recall}%</td><td><strong>${c.f1_score}%</strong></td><td>${c.support}</td></tr>`;
    }).join("");
    $("evCmTable").innerHTML = labels.map((l, r) => `<tr><th>${l}</th>${m.confusion_matrix.matrix[r].map((v, c) => `<td class="${r === c ? "cm-hit" : ""}">${v}</td>`).join("")}</tr>`).join("");
  } catch (err) { showNotice("Lỗi tải đánh giá: " + err.message); }
}

async function onRetrain() {
  if (!confirm("Huấn luyện lại Model 1 từ Database hiện tại?")) return;
  try {
    const r = await callApi("/api/ml/retrain?source=database", { method: "POST" });
    showNotice(`${r.message} (Accuracy: ${r.metrics.accuracy}%)`);
    loadEvaluation();
  } catch (err) { alert(err.message); }
}

// 10. Lich su email
async function loadEmails() {
  try {
    const qs = new URLSearchParams();
    if ($("emSearch").value.trim()) qs.set("search", $("emSearch").value.trim());
    if ($("emFilterSt").value) qs.set("status", $("emFilterSt").value);
    const d = await callApi(`/api/emails?${qs}`);
    emailList = d.items;
    $("emailTableBody").innerHTML = d.items.length
      ? d.items.map((e) => `<tr>
          <td>#${e.email_id}</td>
          <td>${e.order_id ? "#" + e.order_id : "-"}</td>
          <td><strong>${esc(e.recipient_name)}</strong><br><span class="muted">${esc(e.recipient_email)}</span></td>
          <td>${esc(e.subject)}</td>
          <td><span class="tag ${e.status === "Đã gửi" ? "tag-ok" : "tag-low"}">${esc(e.status)}</span></td>
          <td style="font-size:12px;color:#9aa3b2;">${fmtDate(e.created_at)}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-sm" onclick="viewEmail(${e.email_id})">Xem</button>
            <button class="btn btn-red btn-sm" onclick="deleteEmail(${e.email_id})">Xóa</button>
          </td></tr>`).join("")
      : '<tr><td colspan="7" style="text-align:center;">Chưa có lịch sử email.</td></tr>';
  } catch (err) { showNotice("Lỗi tải email: " + err.message); }
}

async function onSendEmail(e) {
  e.preventDefault();
  const oid = parseInt($("emOrderId").value, 10);
  const body = {
    order_id: isNaN(oid) ? null : oid,
    recipient_name: $("emName").value.trim(),
    recipient_email: $("emAddr").value.trim(),
    subject: $("emSubj").value.trim(),
    body: $("emBody").value.trim(),
    status: $("emStatus").value,
  };
  try {
    await callApi("/api/emails", { method: "POST", body: JSON.stringify(body) });
    $("emailForm").reset();
    showNotice("Đã lưu email vào lịch sử.");
    loadEmails();
  } catch (err) { alert(err.message); }
}

function viewEmail(id) {
  const e = emailList.find((x) => x.email_id === id);
  if (!e) return;
  $("modalTitle").textContent = e.subject;
  $("modalBody").innerHTML = `<p><strong>Người nhận:</strong> ${esc(e.recipient_name)} (${esc(e.recipient_email)})</p><p style="margin-top:4px;"><strong>Trạng thái:</strong> ${esc(e.status)} | <strong>Thời gian:</strong> ${fmtDate(e.created_at)}</p><hr style="margin:10px 0;border:none;border-top:1px solid #2e3442;" /><div>${esc(e.body)}</div>`;
  $("detailModal").classList.remove("hidden");
}

async function deleteEmail(id) {
  if (!confirm(`Xóa email #${id}?`)) return;
  try {
    await callApi(`/api/emails/${id}`, { method: "DELETE" });
    showNotice("Đã xóa email.");
    loadEmails();
  } catch (err) { alert(err.message); }
}

const closeModal = () => $("detailModal").classList.add("hidden");

(async function init() {
  if (!token) return;
  try { openDashboard(token, (await callApi("/api/auth/me")).user); }
  catch { doLogout(true); }
})();

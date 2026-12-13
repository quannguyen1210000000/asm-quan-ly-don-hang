const $ = (id) => document.getElementById(id);
let token = localStorage.getItem("order_auth_token") || "";
let page = 1, limit = 20, total = 0, orderList = [], searchTimer = null, lastPredict = null;
const charts = {};

const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function showNotice(msg) {
  const el = $("notice");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3500);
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

// Dang nhap / Dang ky / Quen mat khau
function showAuthMode(mode) {
  setAuthAlert("");
  $("loginForm").classList.toggle("hidden", mode !== "login");
  $("registerForm").classList.toggle("hidden", mode !== "register");
  $("forgotSection").classList.toggle("hidden", mode !== "forgot");
  const titles = {
    login: ["Đăng nhập hệ thống", "Quản lý và phân loại đơn hàng"],
    register: ["Đăng ký tài khoản", "Tạo tài khoản mới để sử dụng hệ thống"],
    forgot: ["Quên mật khẩu", "Nhập tên đăng nhập hoặc email để lấy mã OTP"],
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
    const r = await callApi("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier: $("loginIdent").value.trim(), password: $("loginPass").value }),
    });
    openDashboard(r.access_token, r.user);
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onRegister(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: $("regFullName").value.trim(),
        username: $("regUsername").value.trim(),
        email: $("regEmail").value.trim(),
        password: $("regPass").value,
      }),
    });
    openDashboard(r.access_token, r.user);
    showNotice("Tạo tài khoản thành công.");
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onForgotStep1(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ identifier: $("forgotIdent").value.trim() }),
    });
    $("forgotStep2").classList.remove("hidden");
    $("resetOtp").value = r.demo_otp || "";
    setAuthAlert("info", `${esc(r.message)}<br>Mã OTP (demo): <strong>${esc(r.demo_otp)}</strong>`);
  } catch (err) { setAuthAlert("err", esc(err.message)); }
}

async function onResetPassword(e) {
  e.preventDefault();
  setAuthAlert("");
  try {
    const r = await callApi("/api/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({
        identifier: $("forgotIdent").value.trim(),
        otp_code: $("resetOtp").value.trim(),
        new_password: $("resetNewPass").value,
      }),
    });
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
  loadStats();
  loadOrders();
  loadEvaluation();
}

function doLogout(silent) {
  token = "";
  localStorage.removeItem("order_auth_token");
  $("dashboardPage").classList.add("hidden");
  $("authPage").classList.remove("hidden");
  showAuthMode("login");
  if (!silent) setAuthAlert("info", "Bạn đã đăng xuất.");
}

function openTab(tab) {
  const tabs = {
    overview: ["tabOverview", "menuOverview", "Tổng quan thống kê"],
    orders: ["tabOrders", "menuOrders", "Quản lý đơn hàng"],
    ml: ["tabMl", "menuMl", "Mô hình phân loại đơn hàng (Model 1)"],
  };
  for (const [k, [sec, btn, title]] of Object.entries(tabs)) {
    $(sec).classList.toggle("hidden", k !== tab);
    $(btn).classList.toggle("active", k === tab);
    if (k === tab) $("pageTitle").textContent = title;
  }
  if (tab === "overview") loadStats();
  if (tab === "ml") loadEvaluation();
}

// Thong ke & Bieu do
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
    $("stDoneCount").textContent = `${s.by_status.Completed} đơn đã xong`;

    $("topCustomerTable").innerHTML = s.top_customers.length
      ? s.top_customers.map((c, i) => `<tr><td>${i + 1}</td><td>${esc(c.customer_name)}</td><td><strong>${c.count}</strong></td></tr>`).join("")
      : '<tr><td colspan="3" style="text-align:center;">Chưa có dữ liệu</td></tr>';

    const opt = { responsive: true, maintainAspectRatio: false };
    makeChart("priority", "chartPriority", {
      type: "doughnut",
      data: { labels: ["High", "Medium", "Low"], datasets: [{ data: [s.by_priority.High, s.by_priority.Medium, s.by_priority.Low], backgroundColor: ["#c53030", "#d69e2e", "#2f855a"], borderWidth: 1 }] },
      options: { ...opt, plugins: { legend: { position: "bottom" } } },
    });
    makeChart("status", "chartStatus", {
      type: "bar",
      data: { labels: ["Pending", "Processing", "Completed", "Cancelled"], datasets: [{ label: "Số đơn", data: [s.by_status.Pending, s.by_status.Processing, s.by_status.Completed, s.by_status.Cancelled], backgroundColor: ["#d69e2e", "#2b6cb0", "#2f855a", "#9aa5b1"] }] },
      options: { ...opt, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
    });
    makeChart("monthly", "chartMonthly", {
      type: "line",
      data: {
        labels: s.monthly_trend.map((x) => x.month),
        datasets: [
          { label: "Tổng đơn", data: s.monthly_trend.map((x) => x.total), borderColor: "#1d5b96", backgroundColor: "rgba(29,91,150,0.08)", fill: true, tension: 0.2 },
          { label: "Đơn High", data: s.monthly_trend.map((x) => x.High), borderColor: "#c53030", tension: 0.2 },
        ],
      },
      options: { ...opt, plugins: { legend: { position: "bottom" } }, scales: { y: { beginAtZero: true } } },
    });
  } catch (err) { showNotice("Không tải được thống kê: " + err.message); }
}

// Don hang & Bo loc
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
    $("orderTableBody").innerHTML = `<tr><td colspan="7" style="text-align:center;color:#991b1b;">${esc(err.message)}</td></tr>`;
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
        <td style="white-space:nowrap;font-size:12.5px;color:#555;">${o.created_at ? new Date(o.created_at).toLocaleString("vi-VN") : "-"}</td>
        <td style="white-space:nowrap;">
          <button class="btn btn-light btn-sm" onclick="openDetail(${o.order_id})">Xem</button>
          <button class="btn btn-light btn-sm" onclick="editOrder(${o.order_id})">Sửa</button>
          <button class="btn btn-red btn-sm" onclick="deleteOrder(${o.order_id})">Xóa</button>
        </td></tr>`).join("")
    : '<tr><td colspan="7" style="text-align:center;color:#6b7280;">Không tìm thấy đơn hàng nào.</td></tr>';

  const pages = Math.max(1, Math.ceil(total / limit));
  $("orderCountText").textContent = `Tổng cộng: ${total.toLocaleString("vi-VN")} đơn hàng`;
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
      showNotice(c.ml_prediction ? `Đã thêm đơn #${c.order_id} (ML dự đoán: ${c.priority} - ${c.ml_prediction.confidence}%)` : `Đã thêm đơn #${c.order_id}`);
    }
    resetOrderForm();
    loadOrders();
    loadStats();
  } catch (err) { alert(err.message); }
}

function editOrder(id) {
  const o = orderList.find((x) => x.order_id === id);
  if (!o) return;
  $("orderFormTitle").textContent = `Cập nhật đơn hàng #${o.order_id}`;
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
    loadStats();
  } catch (err) { alert(err.message); }
}

async function openDetail(id) {
  try {
    const d = await callApi(`/api/orders/${id}`), ml = d.ml_analysis;
    $("modalTitle").textContent = `Chi tiết đơn hàng #${d.order_id}`;
    const cmp = ml.predicted_priority === d.priority
      ? `<span style="color:#166534;font-weight:600;">Khớp với nhãn hiện tại (${esc(d.priority)})</span>`
      : `<span style="color:#b45309;font-weight:600;">Mô hình đề xuất ${esc(ml.predicted_priority)} (đang là ${esc(d.priority)})</span>`;
    const kws = ml.matched_keywords.length ? ml.matched_keywords.map((k) => `<span class="kw-item">${esc(k)}</span>`).join("") : "Không có từ khóa nổi bật";
    $("modalBody").innerHTML = `
      <p><strong>Khách hàng:</strong> ${esc(d.customer_name)}</p>
      <p style="margin-top:4px;"><strong>Mô tả:</strong> ${esc(d.product_description)}</p>
      <p style="margin-top:6px;"><strong>Priority:</strong> <span class="tag tag-${esc(d.priority)}">${esc(d.priority)}</span> &nbsp; <strong>Trạng thái:</strong> <span class="st-${esc(d.status)}">${esc(d.status)}</span></p>
      <p style="margin-top:4px;"><strong>Ngày tạo:</strong> ${d.created_at ? new Date(d.created_at).toLocaleString("vi-VN") : "-"}</p>
      <hr style="margin:12px 0;border:none;border-top:1px solid #e2e5ea;" />
      <div class="sub-heading" style="margin-top:0;">Phân tích và gợi ý từ Model 1</div>
      <p><strong>Dự đoán:</strong> <span class="tag tag-${esc(ml.predicted_priority)}">${esc(ml.predicted_priority)}</span> (${ml.confidence}% - ${esc(ml.reliability)})</p>
      <p style="margin-top:4px;">${cmp}</p>
      <p style="margin-top:6px;"><strong>Từ khóa chính:</strong> ${kws}</p>
      <div class="note-box"><strong>Đánh giá:</strong> ${esc(ml.evaluation_note)}</div>
      <p style="margin-top:10px;"><strong>Gợi ý xử lý:</strong></p>
      <ul class="rec-list">${ml.recommendations.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`;
    $("detailModal").classList.remove("hidden");
  } catch (err) { alert(err.message); }
}

const closeModal = () => $("detailModal").classList.add("hidden");

async function onSeedCsv() {
  if (!confirm("Nạp lại toàn bộ dữ liệu từ file orders_dataset.csv?")) return;
  try {
    const r = await callApi("/api/orders/seed?limit=1230&reset=true", { method: "POST" });
    showNotice(r.message);
    page = 1;
    loadOrders();
    loadStats();
  } catch (err) { alert(err.message); }
}

// Model 1: Du doan, Danh gia & Goi y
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
    const r = await callApi("/api/ml/predict", {
      method: "POST",
      body: JSON.stringify({ customer_name: $("mlCustomer").value.trim(), product_description: $("mlDesc").value.trim() }),
    });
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
    $("resKeywords").innerHTML = r.matched_keywords.length ? r.matched_keywords.map((k) => `<span class="kw-item">${esc(k)}</span>`).join("") : "Chưa phát hiện từ khóa nổi bật";
    $("resEval").textContent = r.evaluation_note;
    $("resRecs").innerHTML = r.recommendations.map((x) => `<li>${esc(x)}</li>`).join("");
  } catch (err) { alert(err.message); }
}

async function createFromPredict() {
  if (!lastPredict) return;
  try {
    const c = await callApi("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        customer_name: $("mlCustomer").value.trim() || "Khách hàng mới",
        product_description: $("mlDesc").value.trim(),
        priority: lastPredict.predicted_priority,
        status: lastPredict.suggested_status || "Pending",
      }),
    });
    showNotice(`Đã tạo đơn #${c.order_id} (${c.priority})`);
    loadOrders();
    loadStats();
  } catch (err) { alert(err.message); }
}

async function loadEvaluation() {
  try {
    const m = await callApi("/api/ml/evaluation");
    $("evalInfo").innerHTML = `<strong>Thuật toán:</strong> ${esc(m.algorithm)}<br><strong>Dữ liệu:</strong> ${esc(m.data_source || "orders_dataset.csv")} (${m.total_samples} mẫu - Train: ${m.train_size} / Test: ${m.test_size})`;
    $("evAcc").textContent = `${m.accuracy}%`;
    $("evF1").textContent = `${m.macro_f1}%`;
    $("evVocab").textContent = `${m.vocab_size} từ vựng`;

    const labels = ["High", "Medium", "Low"];
    $("evClassTable").innerHTML = labels.map((l) => {
      const c = m.per_class[l];
      return `<tr><td><span class="tag tag-${l}">${l}</span></td><td>${c.precision}%</td><td>${c.recall}%</td><td><strong>${c.f1_score}%</strong></td><td>${c.support}</td></tr>`;
    }).join("");
    $("evCmTable").innerHTML = labels.map((l, r) => `<tr><th>${l}</th>${m.confusion_matrix.matrix[r].map((v, c) => `<td class="${r === c ? "cm-hit" : ""}">${v}</td>`).join("")}</tr>`).join("");
  } catch (err) { showNotice("Lỗi tải đánh giá mô hình: " + err.message); }
}

async function onRetrain() {
  if (!confirm("Huấn luyện lại Model 1 từ dữ liệu hiện tại trong Database?")) return;
  try {
    const r = await callApi("/api/ml/retrain?source=database", { method: "POST" });
    showNotice(`${r.message} (Accuracy: ${r.metrics.accuracy}%)`);
    loadEvaluation();
  } catch (err) { alert(err.message); }
}

(async function init() {
  if (!token) return;
  try { openDashboard(token, (await callApi("/api/auth/me")).user); }
  catch { doLogout(true); }
})();

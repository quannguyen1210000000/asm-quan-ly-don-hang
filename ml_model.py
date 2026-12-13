# ml_model.py - Model 1: TF-IDF (Unigram + Bigram) + Multinomial Naive Bayes
import csv, math, pickle, random, re, unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV = BASE_DIR / "orders_dataset.csv"
DEFAULT_PKL = BASE_DIR / "models" / "priority_model.pkl"
LABELS = ["High", "Medium", "Low"]
STOPWORDS = {"va", "cua", "cho", "la", "cac", "nhung", "mot", "cai", "chiec", "bo", "oi", "nha", "nhe", "a", "e", "em", "anh", "chi", "minh", "tui", "toi", "shop", "voi", "tai", "o", "den", "tu", "nay", "do", "day", "thi"}

def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))

def extract_features(desc: str, cust: str = "") -> list:
    raw_d, raw_c = (desc or "").strip(), (cust or "").strip()
    tokens = []
    if "!" in raw_d:
        tokens.append("__EXCLAIM__")
    if "???" in raw_d:
        tokens.append("__QUESTION__")
    if "vip" in strip_accents(raw_c).lower():
        tokens.append("__VIP__")
    words = [w for w in re.findall(r"[a-z0-9]+", strip_accents(raw_d).lower()) if not w.isdigit() and len(w) >= 2]
    tokens.extend(w for w in words if w not in STOPWORDS)
    tokens.extend(f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1))
    return tokens

def normalize_priority(raw: str) -> str:
    v = (raw or "").strip().lower()
    return "High" if v in ("high", "h") else "Medium" if v in ("medium", "med", "m") else "Low" if v in ("low", "l") else ""

class OrderPriorityModel:
    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha
        self.labels = list(LABELS)
        self.idf, self.priors, self.probs, self.defaults = {}, {}, {}, {}
        self.vocab, self.metrics, self.trained_at = set(), {}, ""
        self.algorithm = "TF-IDF (Unigram + Bigram) + Multinomial Naive Bayes"

    def _tfidf_vec(self, tokens: list) -> dict:
        tf = Counter(t for t in tokens if t in self.vocab)
        vec = {t: (1.0 + math.log(c)) * self.idf[t] for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def fit(self, samples: list) -> "OrderPriorityModel":
        docs, df, counts = [], Counter(), Counter()
        for desc, cust, lbl in samples:
            if lbl in self.labels:
                toks = extract_features(desc, cust)
                docs.append((toks, lbl))
                counts[lbl] += 1
                df.update(set(toks))

        total = sum(counts.values())
        self.vocab = {t for t, c in df.items() if c >= 2} or set(df)
        self.idf = {t: math.log((total + 1) / (df[t] + 1)) + 1.0 for t in self.vocab}

        weights = {lbl: defaultdict(float) for lbl in self.labels}
        totals = {lbl: 0.0 for lbl in self.labels}
        for toks, lbl in docs:
            for t, w in self._tfidf_vec(toks).items():
                weights[lbl][t] += w
                totals[lbl] += w

        vsize = max(1, len(self.vocab))
        for lbl in self.labels:
            self.priors[lbl] = math.log((counts[lbl] + 1.0) / (total + 3))
            denom = totals[lbl] + self.alpha * vsize
            self.defaults[lbl] = math.log(self.alpha / denom)
            self.probs[lbl] = {t: math.log((weights[lbl].get(t, 0.0) + self.alpha) / denom) for t in self.vocab}

        self.trained_at = datetime.now(timezone.utc).isoformat()
        return self

    def to_dict(self) -> dict:
        return {
            "alpha": self.alpha, "labels": self.labels, "idf": self.idf, "priors": self.priors,
            "probs": self.probs, "defaults": self.defaults, "vocab": list(self.vocab),
            "metrics": self.metrics, "trained_at": self.trained_at, "algorithm": self.algorithm,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "OrderPriorityModel":
        m = cls(d.get("alpha", 0.5))
        m.labels, m.idf = list(d["labels"]), dict(d["idf"])
        m.priors = dict(d.get("priors") or d["class_log_priors"])
        m.probs = {k: dict(v) for k, v in (d.get("probs") or d["feature_log_probs"]).items()}
        m.defaults = dict(d.get("defaults") or d["default_log_probs"])
        m.vocab, m.metrics = set(d["vocab"]), dict(d.get("metrics", {}))
        m.trained_at, m.algorithm = d.get("trained_at", ""), d.get("algorithm", m.algorithm)
        return m

    def _score(self, desc: str, cust: str = ""):
        vec = self._tfidf_vec(extract_features(desc, cust))
        scores, contribs = {}, {lbl: [] for lbl in self.labels}
        for lbl in self.labels:
            s = self.priors[lbl]
            others = [o for o in self.labels if o != lbl]
            for t, w in vec.items():
                lp = self.probs[lbl].get(t, self.defaults[lbl])
                s += w * lp
                avg_o = sum(self.probs[o].get(t, self.defaults[o]) for o in others) / 2
                if w * (lp - avg_o) > 0:
                    contribs[lbl].append((t, w * (lp - avg_o)))
            scores[lbl] = s
        return scores, contribs

    def predict_label(self, desc: str, cust: str = "") -> str:
        scores, _ = self._score(desc, cust)
        return max(self.labels, key=scores.get)

    def predict(self, desc: str, cust: str = "") -> dict:
        scores, contribs = self._score(desc, cust)
        m_log = max(scores.values())
        exps = {lbl: math.exp(scores[lbl] - m_log) for lbl in self.labels}
        total_e = sum(exps.values()) or 1.0
        probs = {lbl: round(exps[lbl] / total_e * 100, 2) for lbl in self.labels}
        pred, conf = max(probs.items(), key=lambda x: x[1])

        pretty = {"__EXCLAIM__": "dấu chấm than (!)", "__QUESTION__": "mô tả mơ hồ (???)", "__VIP__": "khách hàng VIP"}
        kws = [pretty.get(t, t.replace("_", " ")) for t, _ in sorted(contribs[pred], key=lambda x: x[1], reverse=True)[:5]]

        if conf >= 75 and len((desc or "").strip()) >= 20:
            rel, note = "Cao", "Mô tả chứa tín hiệu phân loại rõ ràng, độ tin cậy cao."
        elif conf >= 50:
            rel, note = "Trung bình", "Dự đoán ở mức khá, nên kiểm tra thêm ghi chú giao hàng."
        else:
            rel, note = "Thấp", "Mô tả ngắn hoặc mơ hồ, nhân viên nên xác nhận lại với khách."

        return {
            "predicted_priority": pred, "confidence": conf, "probabilities": probs,
            "matched_keywords": kws, "reliability": rel, "evaluation_note": note,
            "recommendations": build_recommendations(pred, conf, desc, cust),
            "suggested_status": "Processing" if pred == "High" else "Pending",
        }

def build_recommendations(pri: str, conf: float, desc: str, cust: str = "") -> list:
    norm = strip_accents(f"{desc} {cust}").lower()
    if pri == "High":
        recs = [
            "Ưu tiên xử lý trong 30 phút và chuyển trạng thái sang Processing.",
            "Bố trí giao hàng hỏa tốc trong ngày để đảm bảo tiến độ.",
            "Gọi xác nhận trực tiếp vì đơn gắn với khách VIP / sự kiện gấp." if ("vip" in norm or "su kien" in norm) else "Kiểm tra tồn kho ưu tiên và báo mã vận đơn sớm.",
        ]
    elif pri == "Medium":
        recs = ["Xử lý theo quy trình tiêu chuẩn trong ngày (4-8 giờ làm việc)."]
        if "goi truoc" in norm or "cod" in norm:
            recs.append("Ghi chú shipper gọi trước 30 phút và đối soát COD.")
        if "bao hanh" in norm or "cong ty" in norm:
            recs.append("Kèm phiếu bảo hành và chứng từ công ty khi đóng gói.")
        if len(recs) < 3:
            recs.append("Sắp xếp giao theo tuyến định kỳ trong 1-2 ngày tới.")
    else:
        recs = [
            "Có thể gom đơn theo lô / cuối tuần để tiết kiệm chi phí giao.",
            "Giữ trạng thái Pending và lên lịch giao tiết kiệm.",
            "Thông báo thời gian giao dự kiến để khách chủ động nhận hàng.",
        ]
    if conf < 55 or "???" in (desc or ""):
        recs.append("Lưu ý: Mô tả còn thiếu chi tiết, nên nhắn/gọi xác nhận lại với khách.")
    return recs

def evaluate_model(model: OrderPriorityModel, test_samples: list) -> dict:
    idx = {lbl: i for i, lbl in enumerate(LABELS)}
    mat = [[0] * 3 for _ in range(3)]
    correct = 0
    for desc, cust, y_true in test_samples:
        y_pred = model.predict_label(desc, cust)
        mat[idx[y_true]][idx[y_pred]] += 1
        correct += int(y_pred == y_true)

    per_class, f1s = {}, []
    for i, lbl in enumerate(LABELS):
        tp = mat[i][i]
        fp = sum(mat[r][i] for r in range(3) if r != i)
        fn = sum(mat[i][c] for c in range(3) if c != i)
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        f1s.append(f1)
        per_class[lbl] = {"precision": round(p * 100, 2), "recall": round(r * 100, 2), "f1_score": round(f1 * 100, 2), "support": sum(mat[i])}

    return {
        "algorithm": model.algorithm, "accuracy": round(correct / (len(test_samples) or 1) * 100, 2),
        "macro_f1": round(sum(f1s) / 3 * 100, 2), "test_size": len(test_samples),
        "per_class": per_class, "confusion_matrix": {"labels": LABELS, "matrix": mat},
    }

def load_samples_from_csv(csv_path: Path = DEFAULT_CSV) -> list:
    out = []
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            desc = " ".join((row.get("product_description") or "").split())
            cust = " ".join((row.get("customer_name") or "").split())
            pri = normalize_priority(row.get("priority") or "")
            if len(desc) >= 4 and desc not in {"???", "..."} and pri in LABELS:
                out.append((desc, cust, pri))
    return out

def train_and_save_model(samples=None, csv_path=DEFAULT_CSV, model_path=DEFAULT_PKL, source_name="orders_dataset.csv") -> OrderPriorityModel:
    samples = samples if samples is not None else load_samples_from_csv(csv_path)
    rng, by_lbl = random.Random(42), defaultdict(list)
    for item in samples:
        by_lbl[item[2]].append(item)

    train_s, test_s = [], []
    for lbl in LABELS:
        items = list(by_lbl[lbl])
        rng.shuffle(items)
        k = max(1, int(len(items) * 0.2))
        test_s.extend(items[:k])
        train_s.extend(items[k:])
    rng.shuffle(train_s)
    rng.shuffle(test_s)

    metrics = evaluate_model(OrderPriorityModel(0.5).fit(train_s), test_s)
    model = OrderPriorityModel(0.5).fit(samples)
    metrics.update({"train_size": len(train_s), "total_samples": len(samples), "vocab_size": len(model.vocab), "trained_at": model.trained_at, "data_source": source_name})
    model.metrics = metrics
    try:
        model_path.parent.mkdir(parents=True, exist_ok=True)
        with open(model_path, "wb") as f:
            pickle.dump(model.to_dict(), f)
    except OSError:
        pass
    return model

def load_or_train_model(model_path: Path = DEFAULT_PKL, csv_path: Path = DEFAULT_CSV) -> OrderPriorityModel:
    if model_path.exists():
        try:
            with open(model_path, "rb") as f:
                data = pickle.load(f)
            if isinstance(data, dict) and data.get("metrics"):
                return OrderPriorityModel.from_dict(data)
        except Exception:
            pass
    return train_and_save_model(csv_path=csv_path, model_path=model_path)

if __name__ == "__main__":
    m = train_and_save_model()
    print(f"Model 1 OK | Samples: {m.metrics['total_samples']} | Accuracy: {m.metrics['accuracy']}% | Macro F1: {m.metrics['macro_f1']}%")

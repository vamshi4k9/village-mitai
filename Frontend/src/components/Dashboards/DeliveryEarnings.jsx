import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { API_BASE_URL } from "../../constants";
import { getStaffToken } from "../../utils/staffAuth";
import { formatRs } from "../../utils/orderTotals";

// how often the phone's location is sent while the dashboard is open
const SEND_EVERY_MS = 60 * 1000;

const authHeaders = (params) => ({ headers: { Authorization: `Bearer ${getStaffToken()}` }, params });

const formatDateTime = (value) =>
  value
    ? new Date(value).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })
    : "-";

const formatDay = (iso) =>
  iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : "";

// a local date as YYYY-MM-DD (toISOString would shift it to UTC)
const isoDay = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

const addDays = (d, n) => {
  const copy = new Date(d);
  copy.setDate(copy.getDate() + n);
  return copy;
};

// the periods on offer; weeks start on Monday
const PRESETS = {
  today: "Today",
  this_week: "This Week",
  last_week: "Last Week",
  this_month: "This Month",
  last_month: "Last Month",
  custom: "Date Range",
};

const presetRange = (key) => {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const monday = addDays(today, -((today.getDay() + 6) % 7));
  switch (key) {
    case "today":
      return [today, today];
    case "this_week":
      return [monday, today];
    case "last_week":
      return [addDays(monday, -7), addDays(monday, -1)];
    case "this_month":
      return [new Date(today.getFullYear(), today.getMonth(), 1), today];
    case "last_month":
      return [new Date(today.getFullYear(), today.getMonth() - 1, 1), new Date(today.getFullYear(), today.getMonth(), 0)];
    default:
      return null;
  }
};

// Keeps sending the phone's location while the delivery dashboard is open,
// so new orders go to the delivery person nearest the store.
function useShareLocation(enabled) {
  // "off" | "on" | "denied" | "unsupported"
  const [state, setState] = useState(() => ("geolocation" in navigator ? "off" : "unsupported"));
  const lastSent = useRef(0);
  const watchId = useRef(null);

  const send = useCallback((pos) => {
    setState("on");
    if (Date.now() - lastSent.current < SEND_EVERY_MS) return;
    lastSent.current = Date.now();
    axios.post(
      `${API_BASE_URL}/delivery/location/`,
      { latitude: pos.coords.latitude, longitude: pos.coords.longitude },
      authHeaders()
    ).catch((err) => console.error("Location not sent", err));
  }, []);

  const start = useCallback(() => {
    if (!enabled || !("geolocation" in navigator) || watchId.current !== null) return;
    watchId.current = navigator.geolocation.watchPosition(
      send,
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          setState("denied");
          navigator.geolocation.clearWatch(watchId.current);
          watchId.current = null;
        }
      },
      { enableHighAccuracy: true, maximumAge: 30000, timeout: 30000 }
    );
  }, [send, enabled]);

  useEffect(() => {
    if (!enabled) return undefined;
    start();
    // watchPosition only reports when the phone moves; resend the last
    // position every minute so a waiting delivery person stays on duty
    const timer = setInterval(() => {
      if (watchId.current === null) return;
      navigator.geolocation.getCurrentPosition(send, () => {}, { maximumAge: 60000, timeout: 20000 });
    }, SEND_EVERY_MS);
    return () => {
      clearInterval(timer);
      if (watchId.current !== null) navigator.geolocation.clearWatch(watchId.current);
      watchId.current = null;
    };
  }, [start, send, enabled]);

  return { state, retry: start };
}

function StatCard({ label, value, icon }) {
  return (
    <div className="dash-stat">
      <span className="dash-stat-icon">
        <i className={`bi ${icon}`} aria-hidden="true"></i>
      </span>
      <div>
        <p className="dash-stat-value">{formatRs(value.earnings)}</p>
        <p className="dash-stat-label">
          {label} · {value.orders} {value.orders === 1 ? "order" : "orders"}
        </p>
      </div>
    </div>
  );
}

// Earnings of one delivery person: summary cards, then a period (preset or
// date range) with its total, a day by day breakdown and the orders in it.
// The delivery dashboard shows the signed-in person's own (and shares their
// location); the admin dashboard passes personId.
export default function DeliveryEarnings({ personId = null, shareLocation = false }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [preset, setPreset] = useState("this_month");
  const [from, setFrom] = useState(() => isoDay(presetRange("this_month")[0]));
  const [to, setTo] = useState(() => isoDay(presetRange("this_month")[1]));
  const [view, setView] = useState("daily");
  const location = useShareLocation(shareLocation);

  const load = useCallback(async (dayFrom, dayTo) => {
    setLoading(true);
    try {
      const params = { from: dayFrom || undefined, to: dayTo || undefined };
      if (personId) params.delivery_user_id = personId;
      const res = await axios.get(`${API_BASE_URL}/delivery/earnings/`, authHeaders(params));
      setData(res.data);
      setError("");
    } catch (err) {
      setError(err.response?.data?.error || "Could not load the earnings");
    }
    setLoading(false);
  }, [personId]);

  // presets load straight away; a custom range loads with the Show button
  useEffect(() => {
    load(from, to);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);

  const pickPreset = (key) => {
    setPreset(key);
    const range = presetRange(key);
    if (!range) return;
    const [a, b] = range.map(isoDay);
    setFrom(a);
    setTo(b);
    load(a, b);
  };

  const showRange = (e) => {
    e.preventDefault();
    if (!from || !to) {
      setError("Pick both dates");
      return;
    }
    if (from > to) {
      setError("The start date must be on or before the end date");
      return;
    }
    load(from, to);
  };

  const period = data?.period;

  return (
    <div className="dlv-earnings">
      {shareLocation && (
        <div className={`dlv-duty ${location.state === "on" ? "on" : "off"}`}>
          <i className={`bi ${location.state === "on" ? "bi-geo-alt-fill" : "bi-geo-alt"}`} aria-hidden="true"></i>
          <span>
            {location.state === "on" && "On duty: your location is shared, so nearby orders come to you. Keep this page open."}
            {location.state === "off" && "Turning on location sharing..."}
            {location.state === "denied" && "Location is blocked. Allow location for this site to get orders automatically."}
            {location.state === "unsupported" && "This browser can't share location, so orders are given to you by the admin."}
          </span>
          {location.state === "denied" && (
            <button type="button" className="dash-btn secondary" onClick={location.retry}>Try Again</button>
          )}
        </div>
      )}

      {data && (
        <>
          <div className="dash-stats">
            <StatCard label="Total Earnings" value={data.total} icon="bi-wallet2" />
            <StatCard label="This Month" value={data.current_month} icon="bi-calendar-check" />
            <StatCard label="Last Month" value={data.last_month} icon="bi-calendar-minus" />
            <StatCard label="This Week" value={data.current_week} icon="bi-calendar-week" />
            <StatCard label="Last Week" value={data.last_week} icon="bi-calendar2-week" />
          </div>
          <p className="dlv-rate">
            Pay:{" "}
            {data.pay_type === "percent"
              ? `${Number(data.pay_value)}% of each order's total`
              : `${formatRs(data.pay_value)} per delivered order`}
            {" "}· Orders to deliver now: {data.open_orders}
          </p>
        </>
      )}

      <div className="dlv-period">
        <div className="dlv-presets" role="tablist" aria-label="Earnings period">
          {Object.entries(PRESETS).map(([key, label]) => (
            <button key={key} type="button" role="tab" aria-selected={preset === key}
                    className={`dlv-chip ${preset === key ? "selected" : ""}`} onClick={() => pickPreset(key)}>
              {label}
            </button>
          ))}
        </div>

        {preset === "custom" && (
          <form className="dlv-range" onSubmit={showRange}>
            <label>
              From
              <input type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} />
            </label>
            <label>
              To
              <input type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} />
            </label>
            <button className="dash-btn" disabled={loading}>Show</button>
          </form>
        )}

        {error && <div className="dash-message error">{error}</div>}

        {period && (
          <div className="dlv-period-total">
            <div>
              <span className="dlv-period-label">
                {formatDay(period.from)}{period.to && period.to !== period.from ? ` – ${formatDay(period.to)}` : ""}
              </span>
              <strong>{formatRs(period.earnings)}</strong>
            </div>
            <span>{period.orders} {period.orders === 1 ? "order" : "orders"} delivered</span>
          </div>
        )}

        {period && period.orders > 0 && (
          <>
            <div className="dlv-presets">
              <button type="button" className={`dlv-chip ${view === "daily" ? "selected" : ""}`} onClick={() => setView("daily")}>
                Day by Day
              </button>
              <button type="button" className={`dlv-chip ${view === "orders" ? "selected" : ""}`} onClick={() => setView("orders")}>
                Orders
              </button>
            </div>
            <div className="dlv-orders">
              {view === "daily" ? (
                <table>
                  <thead>
                    <tr><th>Date</th><th>Orders</th><th>Earnings</th></tr>
                  </thead>
                  <tbody>
                    {data.daily.map((d) => (
                      <tr key={d.date}>
                        <td>{formatDay(d.date)}</td>
                        <td>{d.orders}</td>
                        <td><strong>{formatRs(d.earnings)}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <table>
                  <thead>
                    <tr><th>Order</th><th>Delivered</th><th>Store</th><th>Order Total</th><th>Pay</th></tr>
                  </thead>
                  <tbody>
                    {data.orders.map((o) => (
                      <tr key={o.order_number}>
                        <td>{o.order_number}</td>
                        <td>{formatDateTime(o.delivered_at)}</td>
                        <td>{o.store}</td>
                        <td>{formatRs(o.order_total)}</td>
                        <td><strong>{formatRs(o.pay)}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </>
        )}
        {period && period.orders === 0 && <p className="dlv-rate">No orders delivered in this period.</p>}
      </div>
    </div>
  );
}

// Admin dashboard: pick a delivery person to see their earnings
export function AdminDeliveryEarnings() {
  const [people, setPeople] = useState([]);
  const [personId, setPersonId] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open || people.length) return;
    axios.get(`${API_BASE_URL}/delivery-staff/`, authHeaders())
      .then((res) => {
        setPeople(res.data);
        if (res.data.length) setPersonId(String(res.data[0].id));
      })
      .catch((err) => console.error("Failed to load delivery staff", err));
  }, [open, people.length]);

  return (
    <div className="dlv-admin">
      <button type="button" className="dash-btn secondary" onClick={() => setOpen((v) => !v)}>
        <i className="bi bi-cash-stack" aria-hidden="true"></i>
        <span>{open ? "Hide" : "Show"} Delivery Earnings</span>
      </button>
      {open && (
        <div className="dlv-admin-body">
          {people.length === 0 ? (
            <p className="dlv-rate">No delivery people yet.</p>
          ) : (
            <>
              <label className="dlv-person">
                Delivery person
                <select value={personId} onChange={(e) => setPersonId(e.target.value)}>
                  {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </label>
              {personId && <DeliveryEarnings key={personId} personId={personId} />}
            </>
          )}
        </div>
      )}
    </div>
  );
}

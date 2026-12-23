import axios from "axios";
import React, { useEffect, useState } from "react";
import "../styles/TableView.css";
import { API_BASE_URL, API_BASE_URL_MEDIA } from "../constants";
import { isPiece, formatWeight, formatQuantity } from "../utils/pricing";
import { formatDeliveryDate } from "../utils/deliveryDate";
import { orderBreakdown, formatRs } from "../utils/orderTotals";
import { orderLabel } from "../utils/orderNumber";
import { getStaffToken } from "../utils/staffAuth";
import DeliveryProofModal from "./DeliveryProofModal";

// straight-line distance in metres between two points
const distanceMetres = (lat1, lng1, lat2, lng2) => {
  const rad = (d) => (d * Math.PI) / 180;
  const a =
    Math.sin(rad(lat2 - lat1) / 2) ** 2 +
    Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lng2 - lng1) / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(a));
};

const formatDistance = (m) => (m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`);

// label and badge colour class for each order status
const STATUS_META = {
  ORDERED: { label: "Ordered", className: "ordered" },
  IN_PROGRESS: { label: "Preparing", className: "in-progress" },
  SHIPPING: { label: "Shipping", className: "shipping" },
  OUT_FOR_DELIVERY: { label: "Out for Delivery", className: "out-for-delivery" },
  DELIVERED: { label: "Delivered", className: "delivered" },
};

const getStatusMeta = (status) =>
  STATUS_META[status] || { label: status, className: "other" };

const ADMIN_TABS = [
  { key: "preparation", label: "Preparation", icon: "bi-fire" },
  { key: "shipping", label: "Shipping", icon: "bi-box-seam" },
  { key: "delivery", label: "Delivery", icon: "bi-truck" },
];

function TableView({ invoices = [], userRole, setInvoices }) {
  const [expandedInvoiceId, setExpandedInvoiceId] = useState(null);
  const [activeTab, setActiveTab] = useState("preparation");
  // "" shows every store; staff at one store can pick theirs
  const [storeFilter, setStoreFilter] = useState("");
  // order being closed with a delivery photo
  const [proofInvoice, setProofInvoice] = useState(null);
  // admins only: delivery people orders can be assigned to
  const [deliveryStaff, setDeliveryStaff] = useState([]);

  useEffect(() => {
    if (userRole !== "Admin") return;
    const token = getStaffToken();
    axios
      .get(`${API_BASE_URL}/delivery-staff/`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      .then((res) => setDeliveryStaff(res.data))
      .catch((err) => console.error("Failed to load delivery staff", err));
  }, [userRole]);

  // delivery people who work at the order's store (everyone when it has none)
  const staffForInvoice = (invoice) =>
    invoice.store
      ? deliveryStaff.filter((p) => p.store_ids.includes(invoice.store.id))
      : deliveryStaff;

  const assignDelivery = async (invoiceId, personId) => {
    try {
      const token = getStaffToken();
      const res = await axios.post(
        `${API_BASE_URL}/order-detail/${invoiceId}/assign/`,
        { delivery_user_id: personId || null },
        { headers: token ? { Authorization: `Bearer ${token}` } : {} }
      );
      setInvoices((prev) => prev.map((inv) => (inv.id === invoiceId ? res.data : inv)));
    } catch (error) {
      console.error("Error assigning delivery:", error);
      alert(error.response?.data?.error || "Failed to assign the order.");
    }
  };

  const storeNames = [
    ...new Set(invoices.map((i) => i.store?.name).filter(Boolean)),
  ].sort();
  const byStore = (list) =>
    storeFilter ? list.filter((i) => i.store?.name === storeFilter) : list;

  const toggleInvoiceDetails = (invoiceId) => {
    setExpandedInvoiceId((prevId) => (prevId === invoiceId ? null : invoiceId));
  };

  const updateInvoiceStatus = async (invoiceId, newStatus) => {
    // an order can only be closed with a delivery photo
    if (newStatus === "DELIVERED") {
      setProofInvoice(invoices.find((inv) => inv.id === invoiceId) || null);
      return;
    }
    try {
      // staff only: the server checks the login
      const token = getStaffToken();
      await axios.patch(
        `${API_BASE_URL}/order-detail/${invoiceId}/`,
        { status: newStatus },
        { headers: token ? { Authorization: `Bearer ${token}` } : {} }
      );
      setInvoices((prev) =>
        prev.map((inv) =>
          inv.id === invoiceId ? { ...inv, status: newStatus } : inv
        )
      );
    } catch (error) {
      console.error("Error updating invoice status:", error);
      alert(error.response?.data?.error || "Failed to update status.");
    }
  };

  const handleDelivered = (updated) => {
    setInvoices((prev) => prev.map((inv) => (inv.id === updated.id ? updated : inv)));
    setProofInvoice(null);
  };

  const preparationInvoices = invoices.filter(
    (i) => i.status === "ORDERED" || i.status === "IN_PROGRESS"
  );

  const shippingInvoices = invoices.filter((i) => i.status === "SHIPPING");

  // out for delivery first, then the rest; newest first in each
  const newestFirst = (a, b) => new Date(b.order_date) - new Date(a.order_date);
  const outForDeliveryFirst = (list) => [
    ...list.filter((i) => i.status === "OUT_FOR_DELIVERY").sort(newestFirst),
    ...list.filter((i) => i.status !== "OUT_FOR_DELIVERY").sort(newestFirst),
  ];

  const deliveryInvoices = outForDeliveryFirst(
    invoices.filter((i) => i.status === "OUT_FOR_DELIVERY" || i.status === "DELIVERED")
  );

  const tabCounts = {
    preparation: byStore(preparationInvoices).length,
    shipping: byStore(shippingInvoices).length,
    delivery: byStore(deliveryInvoices).length,
  };

  const getCurrentInvoices = () => {
    if (userRole === "Admin") {
      if (activeTab === "preparation") return preparationInvoices;
      if (activeTab === "shipping") return shippingInvoices;
      if (activeTab === "delivery") return deliveryInvoices;
    } else if (userRole === "Maker") {
      return preparationInvoices.filter((i) => i.status === "IN_PROGRESS");
    } else if (userRole === "Delivery") {
      return outForDeliveryFirst([...deliveryInvoices, ...shippingInvoices]);
    }
    return [];
  };

  const getStatusOptions = () => {
    if (userRole === "Maker") {
      return [
        { value: "IN_PROGRESS", label: "Preparing" },
        { value: "SHIPPING", label: "Shipping" },
      ];
    } else if (userRole === "Delivery") {
      return [
        { value: "OUT_FOR_DELIVERY", label: "Out for Delivery" },
        { value: "DELIVERED", label: "Delivered" },
      ];
    }
    return [
      { value: "ORDERED", label: "Ordered" },
      { value: "IN_PROGRESS", label: "Preparing" },
      { value: "SHIPPING", label: "Shipping" },
      { value: "OUT_FOR_DELIVERY", label: "Out for Delivery" },
      { value: "DELIVERED", label: "Delivered" },
    ];
  };

  const currentInvoices = byStore(getCurrentInvoices());
  const statusOptions = getStatusOptions();

  return (
    <div className="odash">
      {/* Admin Tabs */}
      {userRole === "Admin" ? (
        <div className="odash-tabs" role="tablist">
          {ADMIN_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.key}
              className={`odash-tab ${activeTab === tab.key ? "active" : ""}`}
              onClick={() => setActiveTab(tab.key)}
            >
              <i className={`bi ${tab.icon}`} aria-hidden="true"></i>
              <span className="odash-tab-label">{tab.label}</span>
              <span className="odash-tab-count">{tabCounts[tab.key]}</span>
            </button>
          ))}
        </div>
      ) : (
        <p className="odash-count">
          {currentInvoices.length} {currentInvoices.length === 1 ? "order" : "orders"}
        </p>
      )}

      {storeNames.length > 1 && (
        <div className="odash-store-filter">
          <label htmlFor="odash-store-select">
            <i className="bi bi-shop" aria-hidden="true"></i> Store
          </label>
          <select
            id="odash-store-select"
            value={storeFilter}
            onChange={(e) => setStoreFilter(e.target.value)}
          >
            <option value="">All stores</option>
            {storeNames.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
        </div>
      )}

      {/* Invoice List */}
      {currentInvoices.length === 0 ? (
        <div className="dash-message">
          <i className="bi bi-inbox" aria-hidden="true"></i>
          No invoices available
        </div>
      ) : (
        <div className="odash-list">
          {currentInvoices.map((invoice) => {
            const expanded = expandedInvoiceId === invoice.id;
            const status = getStatusMeta(invoice.status);
            const itemCount = invoice.transactions?.length || 0;
            // a status this role cannot set (e.g. Shipping for Delivery) is still
            // listed, disabled, so the dropdown shows the real status and
            // every option below it can be picked
            const hasCurrentStatus = statusOptions.some(
              (opt) => opt.value === invoice.status
            );

            return (
              <div
                key={invoice.id}
                className={`odash-card ${expanded ? "expanded" : ""}`}
              >
                {/* Invoice Row */}
                <div
                  className="odash-row"
                  onClick={(e) => {
                    if (!e.target.closest("select")) {
                      toggleInvoiceDetails(invoice.id);
                    }
                  }}
                >
                  <div className="odash-id-block">
                    <div className="odash-id">
                      Order {orderLabel(invoice)}
                      {invoice.order_type === "offline" && (
                        <span className="odash-offline">Offline</span>
                      )}
                    </div>
                    <div className="odash-date">
                      {new Date(invoice.order_date).toLocaleString()}
                    </div>
                    {invoice.store && (
                      <div className="odash-store">
                        <i className="bi bi-shop" aria-hidden="true"></i>
                        {invoice.store.name}
                      </div>
                    )}
                    {userRole === "Admin" && invoice.order_type !== "offline" && (
                      <div className={`odash-assignee ${invoice.assigned_to ? "" : "unassigned"}`}>
                        <i className="bi bi-person-badge" aria-hidden="true"></i>
                        {invoice.assigned_to ? invoice.assigned_to.name : "Not assigned"}
                      </div>
                    )}
                    {invoice.delivery_date && invoice.order_type !== "offline" && (
                      <div className="odash-deliver">
                        <i className="bi bi-calendar-check" aria-hidden="true"></i>
                        Deliver {formatDeliveryDate(invoice.delivery_date)}
                        {invoice.is_scheduled && (
                          <span className="odash-scheduled">Scheduled</span>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="odash-items-count">
                    {itemCount} {itemCount === 1 ? "item" : "items"}
                  </div>

                  <div className="odash-amount">
                    Rs.{parseFloat(invoice.net_amount).toFixed(2)}
                    {/* part paid from the wallet / rewards: what is left to collect */}
                    {invoice.payment_mode === "CASH" && Number(invoice.amount_due) < Number(invoice.net_amount) && (
                      <span className="odash-item-note">Collect {formatRs(invoice.amount_due)}</span>
                    )}
                    {invoice.payment_mode === "WALLET" && (
                      <span className="odash-item-note">Paid from wallet</span>
                    )}
                  </div>

                  <span className={`odash-status ${status.className}`}>
                    {status.label}
                  </span>

                  <select
                    className="odash-status-select"
                    aria-label={`Change status of order ${orderLabel(invoice)}`}
                    value={invoice.status}
                    onChange={(e) => {
                      e.stopPropagation();
                      updateInvoiceStatus(invoice.id, e.target.value);
                    }}
                    onClick={(e) => e.stopPropagation()}
                    // delivery staff see a delivered order for 24 hours, read only
                    disabled={userRole === "Delivery" && invoice.status === "DELIVERED"}
                  >
                    {!hasCurrentStatus && (
                      <option value={invoice.status} disabled>
                        {status.label}
                      </option>
                    )}
                    {statusOptions.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>

                  <button
                    type="button"
                    className="odash-toggle"
                    aria-expanded={expanded}
                    aria-label={expanded ? "Hide order details" : "Show order details"}
                  >
                    <i className="bi bi-chevron-down" aria-hidden="true"></i>
                  </button>
                </div>

                {/* Expanded Details */}
                {expanded && (
                  <div className="odash-details">
                    <p className="odash-payment">
                      <span>Payment</span>
                      {invoice.payment_mode}
                    </p>

                    {/* only the assigned delivery person sees the order */}
                    {userRole === "Admin" && invoice.order_type !== "offline" && (
                      <div className="odash-assign">
                        <label htmlFor={`odash-assign-${invoice.id}`}>Delivery person</label>
                        <select
                          id={`odash-assign-${invoice.id}`}
                          value={invoice.assigned_to?.id || ""}
                          onChange={(e) => assignDelivery(invoice.id, e.target.value)}
                        >
                          <option value="">Not assigned</option>
                          {staffForInvoice(invoice).map((p) => (
                            <option key={p.id} value={p.id}>{p.name}</option>
                          ))}
                        </select>
                        {staffForInvoice(invoice).length === 0 && (
                          <span className="odash-assign-note">
                            No delivery staff at this store. Tick the store on their staff account in the admin.
                          </span>
                        )}
                      </div>
                    )}

                    {/* store the order is made at and picked up from */}
                    {invoice.store && (
                      <div className="odash-delivery odash-pickup">
                        <div className="odash-delivery-text">
                          <div className="odash-delivery-name">
                            <i className="bi bi-shop" aria-hidden="true"></i> Pick up from {invoice.store.name}
                          </div>
                          {invoice.store.address && (
                            <div className="odash-delivery-address">
                              {invoice.store.address}
                            </div>
                          )}
                        </div>

                        {userRole === "Delivery" && (
                          <div className="odash-delivery-actions">
                            <button
                              type="button"
                              className="dash-btn"
                              onClick={(e) => {
                                e.stopPropagation();
                                window.open(
                                  `https://www.google.com/maps/dir/?api=1&destination=${invoice.store.latitude},${invoice.store.longitude}`,
                                  "_blank"
                                );
                              }}
                            >
                              <i className="bi bi-geo-alt" aria-hidden="true"></i>
                              Store map
                            </button>
                          </div>
                        )}
                      </div>
                    )}

                    {/* 🔥 SHOW ADDRESS ONLY FOR DELIVERY */}
                    {userRole === "Delivery" && invoice.address && (
                      <div className="odash-delivery">
                        <div className="odash-delivery-text">
                          <div className="odash-delivery-name">
                            {invoice.address.name}
                            <span>{invoice.address.phone_number}</span>
                          </div>

                          <div className="odash-delivery-address">
                            {invoice.address.address1}
                          </div>
                        </div>

                        <div className="odash-delivery-actions">
                          {/* MAP */}
                          {invoice.address.latitude && invoice.address.longitude && (
                            <button
                              type="button"
                              className="dash-btn"
                              onClick={(e) => {
                                e.stopPropagation();
                                // route from the store to the customer
                                const origin = invoice.store
                                  ? `&origin=${invoice.store.latitude},${invoice.store.longitude}`
                                  : "";
                                window.open(
                                  `https://www.google.com/maps/dir/?api=1${origin}&destination=${invoice.address.latitude},${invoice.address.longitude}`,
                                  "_blank"
                                );
                              }}
                            >
                              <i className="bi bi-geo-alt" aria-hidden="true"></i>
                              Map
                            </button>
                          )}

                          {/* CALL */}
                          <a
                            href={`tel:${invoice.address.phone_number}`}
                            className="dash-btn secondary"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <i className="bi bi-telephone" aria-hidden="true"></i>
                            Call
                          </a>
                        </div>
                      </div>
                    )}

                    {/* delivery person: close the order from here */}
                    {userRole === "Delivery" && invoice.status === "OUT_FOR_DELIVERY" && (
                      <button
                        type="button"
                        className="dash-btn odash-deliver-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          setProofInvoice(invoice);
                        }}
                      >
                        <i className="bi bi-camera" aria-hidden="true"></i>
                        Mark Delivered (photo)
                      </button>
                    )}

                    {/* how, where and when it was handed over */}
                    {invoice.delivery_proof && (() => {
                      const p = invoice.delivery_proof;
                      const addr = invoice.address;
                      const hasSpot = p.latitude != null && p.longitude != null;
                      const away =
                        hasSpot && addr?.latitude && addr?.longitude
                          ? distanceMetres(p.latitude, p.longitude, addr.latitude, addr.longitude)
                          : null;
                      return (
                        <div className="odash-proof">
                          <div className="odash-proof-photos">
                            {p.photos.map((src, i) => (
                              <a key={src} href={src} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>
                                <img src={src} alt={`Delivery of order ${orderLabel(invoice)}, photo ${i + 1}`} />
                              </a>
                            ))}
                          </div>
                          <div className="odash-proof-text">
                            <strong>
                              <i className="bi bi-patch-check-fill" aria-hidden="true"></i> Proof of delivery
                            </strong>
                            {p.delivered_at && (
                              <span>{new Date(p.delivered_at).toLocaleString()}</span>
                            )}
                            {p.delivered_by && <span>By {p.delivered_by}</span>}
                            {hasSpot ? (
                              <span>
                                <a
                                  href={`https://www.google.com/maps?q=${p.latitude},${p.longitude}`}
                                  target="_blank"
                                  rel="noreferrer"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  Delivered here (map)
                                </a>
                                {away != null && (
                                  <em className={away > 300 ? "far" : ""}>
                                    {" "}· {formatDistance(away)} from the customer's pin
                                  </em>
                                )}
                              </span>
                            ) : (
                              <span className="odash-proof-warn">Location not shared</span>
                            )}
                          </div>
                        </div>
                      );
                    })()}

                    <div className="odash-items">
                      {invoice.transactions.map((t, i) => (
                        <div key={i} className="odash-item">
                          <img
                            src={`${API_BASE_URL_MEDIA}${t.item.image}`}
                            alt={t.item.name}
                            onError={(e) => (e.target.style.display = "none")}
                          />
                          <div className="odash-item-text">
                            <strong>{t.item.name}</strong>
                            <span>
                              {isPiece(t.weight)
                                ? `By Piece: ${formatQuantity(t.quantity, t.weight)}`
                                : `By Weight: ${formatWeight(t.weight)} x${t.quantity}`}
                            </span>
                          </div>
                          {(() => {
                            // prices as saved when the order was placed
                            const qty = t.quantity;
                            const selling = Number(t.item_amount) * qty;
                            const mrp = t.mrp_price != null ? Number(t.mrp_price) * qty : selling;
                            const couponShare = Number(t.coupon_discount || 0);
                            const free = t.free_quantity || 0;
                            return (
                              <span className="odash-item-price">
                                {mrp > selling && (
                                  <span className="odash-price-old">{formatRs(mrp)}</span>
                                )}
                                <span>{formatRs(selling)}</span>
                                {free > 0 && (
                                  <span className="odash-item-note">{t.is_reward ? "Free: referral reward" : `${free} free (offer)`}</span>
                                )}
                                {free === 0 && couponShare > 0 && (
                                  <span className="odash-item-note">Coupon - {formatRs(couponShare)}</span>
                                )}
                              </span>
                            );
                          })()}
                        </div>
                      ))}
                    </div>

                    {/* amounts as saved when the order was placed */}
                    <div className="odash-summary">
                      {(() => {
                const b = orderBreakdown(invoice);
                return (
                  <>
                    {/* same rows as the checkout summary */}
                    <div className="odash-summary-row">
                      <span>Items{b.itemCount != null ? ` (${b.itemCount})` : ""}</span>
                      <span>{formatRs(b.mrpTotal)}</span>
                    </div>
                    {b.itemDiscount > 0 && (
                      <div className="odash-summary-row saving">
                        <span>Item Discount</span>
                        <span>- {formatRs(b.itemDiscount)}</span>
                      </div>
                    )}
                    {b.coupon > 0 && (
                      <div className="odash-summary-row saving">
                        <span>
                          Coupon Discount
                          {b.couponCode ? ` (${b.couponCode}${invoice.coupon_type === "bogo" ? ", Buy X Get Y" : ""})` : ""}
                        </span>
                        <span>- {formatRs(b.coupon)}</span>
                      </div>
                    )}
                    {b.coupon === 0 && b.couponCode && (
                      <div className="odash-summary-row">
                        <span>Coupon</span>
                        <span>{b.couponCode}</span>
                      </div>
                    )}
                    {b.deliveryCharge != null && (
                      <div className="odash-summary-row">
                        <span>Delivery Charges</span>
                        <span className={b.deliveryCharge > 0 ? "" : "odash-free"}>
                          {b.deliveryCharge > 0 ? formatRs(b.deliveryCharge) : "FREE"}
                        </span>
                      </div>
                    )}
                    {b.packingCharge != null && (
                      <div className="odash-summary-row">
                        <span>Packing & Handling</span>
                        <span className={b.packingCharge > 0 ? "" : "odash-free"}>
                          {b.packingCharge > 0 ? formatRs(b.packingCharge) : "FREE"}
                        </span>
                      </div>
                    )}
                    {b.adjustment !== 0 && (
                      <div className="odash-summary-row">
                        <span>Delivery & adjustments</span>
                        <span>{b.adjustment < 0 ? "- " : ""}{formatRs(Math.abs(b.adjustment))}</span>
                      </div>
                    )}
                  </>
                );
              })()}
                      <div className="odash-summary-row total">
                        <span>Total</span>
                        <span>{formatRs(invoice.net_amount)}</span>
                      </div>
                      {Number(invoice.reward_discount) > 0 && (
                        <div className="odash-summary-row">
                          <span>Referral reward</span>
                          <span>- {formatRs(invoice.reward_discount)}</span>
                        </div>
                      )}
                      {Number(invoice.wallet_amount) > 0 && (
                        <div className="odash-summary-row">
                          <span>Paid from wallet</span>
                          <span>- {formatRs(invoice.wallet_amount)}</span>
                        </div>
                      )}
                      {(Number(invoice.reward_discount) > 0 || Number(invoice.wallet_amount) > 0) && (
                        <div className="odash-summary-row total">
                          <span>{invoice.payment_mode === "CASH" ? "Collect in cash" : "Paid online"}</span>
                          <span>{formatRs(invoice.amount_due)}</span>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {proofInvoice && (
        <DeliveryProofModal
          invoice={proofInvoice}
          onClose={() => setProofInvoice(null)}
          onDelivered={handleDelivered}
        />
      )}
    </div>
  );
}

export default TableView;

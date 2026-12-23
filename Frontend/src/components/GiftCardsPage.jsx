import React, { useCallback, useContext, useEffect, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { API_BASE_URL, SESSION_TOKEN } from "../constants";
import { getValidAccessToken } from "../utils/auth";
import { formatRs } from "../utils/orderTotals";
import { CartContext } from "./CartContext";
import GoogleLoginButton from "./GoogleLoginButton";
import "../styles/Referral.css";

const formatDate = (value) =>
  value ? new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "";

const STATUS_LABELS = {
  active: "Not used yet",
  redeemed: "Redeemed",
  expired: "Expired",
  locked: "Locked (wrong PINs)",
};

// One gift card as a card: code, PIN, amount and expiry
function GiftCard({ card, onCopy, onRedeem, busy }) {
  return (
    <div className={`gc-card ${card.status !== "active" ? "used" : ""}`}>
      <div className="gc-card-top">
        <span className="gc-brand">Village Mitai Gift Card</span>
        <span className="gc-amount">{formatRs(card.amount).replace(".00", "")}</span>
      </div>
      <div className="gc-field">
        <span>Code</span>
        <strong>{card.code}</strong>
      </div>
      {card.pin && (
        <div className="gc-field">
          <span>PIN</span>
          <strong>{card.pin}</strong>
        </div>
      )}
      <div className="gc-card-foot">
        <span>Valid till {formatDate(card.valid_to)}</span>
        <span>{STATUS_LABELS[card.status] || card.status}</span>
      </div>
      {card.status === "active" && (
        <div className="gc-actions">
          <button type="button" className="ref-btn secondary"
                  onClick={() => onCopy(`Village Mitai gift card worth ${formatRs(card.amount)}\nCode: ${card.code}\nPIN: ${card.pin}\nValid till ${formatDate(card.valid_to)}\nRedeem at ${window.location.origin}/gift-cards`)}>
            <i className="bi bi-copy" aria-hidden="true"></i> Copy to Share
          </button>
          <button type="button" className="ref-btn" disabled={busy} onClick={() => onRedeem(card.code, card.pin)}>
            Add to My Wallet
          </button>
        </div>
      )}
    </div>
  );
}

export default function GiftCardsPage() {
  const { triggerToast } = useContext(CartContext);
  const [config, setConfig] = useState(null);
  const [signedIn, setSignedIn] = useState(null);
  const [loginError, setLoginError] = useState("");
  const [amount, setAmount] = useState("500");
  const [buyError, setBuyError] = useState("");
  const [buying, setBuying] = useState(false);
  const [newCard, setNewCard] = useState(null);
  const [code, setCode] = useState("");
  const [pin, setPin] = useState("");
  const [redeemMsg, setRedeemMsg] = useState(null);
  const [redeeming, setRedeeming] = useState(false);

  const load = useCallback(async () => {
    const token = await getValidAccessToken();
    setSignedIn(!!token);
    try {
      const res = await axios.get(`${API_BASE_URL}/gift-cards/`, token ? SESSION_TOKEN : {});
      setConfig(res.data);
    } catch (err) {
      console.error("Failed to load gift cards", err);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const copy = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      triggerToast("Gift card details copied", 1500);
    } catch {
      triggerToast("Could not copy. Please copy it by hand.", 2000);
    }
  };

  const buy = async () => {
    setBuyError("");
    const value = Number(amount);
    if (!config || !value || value < Number(config.min_amount) || value > Number(config.max_amount)) {
      setBuyError(`Pick an amount from Rs.${Number(config?.min_amount || 0)} to Rs.${Number(config?.max_amount || 0)}`);
      return;
    }
    setBuying(true);
    try {
      const orderRes = await axios.post(`${API_BASE_URL}/gift-cards/order/`, { amount: value }, SESSION_TOKEN);
      const order = orderRes.data;
      const rzp = new window.Razorpay({
        key: order.key,
        amount: order.amount,
        currency: order.currency,
        name: "Village Mitai",
        description: `Gift card worth Rs.${value}`,
        order_id: order.order_id,
        theme: { color: "#4b2a0d" },
        handler: async (response) => {
          try {
            const res = await axios.post(`${API_BASE_URL}/gift-cards/buy/`, response, SESSION_TOKEN);
            setNewCard(res.data);
            load();
          } catch (err) {
            setBuyError(err.response?.data?.error ||
              `Payment received but the gift card could not be made. Please contact us with payment id ${response.razorpay_payment_id}.`);
          }
          setBuying(false);
        },
        modal: { ondismiss: () => setBuying(false) },
      });
      rzp.on("payment.failed", (resp) => {
        setBuyError(resp.error?.description || "Payment failed");
        setBuying(false);
      });
      rzp.open();
    } catch (err) {
      setBuyError(err.response?.data?.error || "Payment could not be started. Please try again.");
      setBuying(false);
    }
  };

  const redeem = async (redeemCode, redeemPin) => {
    setRedeemMsg(null);
    if (!redeemCode.trim() || !redeemPin.trim()) {
      setRedeemMsg({ ok: false, text: "Enter the gift card code and PIN" });
      return;
    }
    setRedeeming(true);
    try {
      const res = await axios.post(
        `${API_BASE_URL}/wallet/redeem-voucher/`,
        { code: redeemCode.trim(), pin: redeemPin.trim() },
        SESSION_TOKEN
      );
      setRedeemMsg({ ok: true, text: `${res.data.message}. Wallet balance: ${formatRs(res.data.balance)}` });
      setCode("");
      setPin("");
      if (newCard && newCard.code === redeemCode) setNewCard(null);
      load();
    } catch (err) {
      setRedeemMsg({ ok: false, text: err.response?.data?.error || "Could not redeem the gift card" });
    }
    setRedeeming(false);
  };

  const otherCards = (config?.cards || []).filter((c) => !newCard || c.code !== newCard.code);

  return (
    <div className="ref-page">
      <div className="ref-hero">
        <h1 className="page-title">Gift Cards</h1>
        <p>Give the gift of sweets. Buy a gift card, share its code and PIN, and they add it to their wallet.</p>
      </div>

      {signedIn === false ? (
        <div className="ref-card ref-center">
          <p>Sign in to buy or redeem a gift card.</p>
          <GoogleLoginButton onLogin={() => { setLoginError(""); load(); }} onError={setLoginError} />
          {loginError && <p className="referral-error">{loginError}</p>}
        </div>
      ) : (
        <div className="ref-grid">
          <div className="ref-card">
            <h3 className="section-title">Buy a Gift Card</h3>
            <div className="gc-amounts" role="radiogroup" aria-label="Gift card amount">
              {(config?.amounts || [500, 1000, 2000]).map((a) => (
                <button key={a} type="button" role="radio" aria-checked={Number(amount) === a}
                        className={`gc-amount-btn ${Number(amount) === a ? "selected" : ""}`}
                        onClick={() => { setAmount(String(a)); setBuyError(""); }}>
                  Rs.{a}
                </button>
              ))}
            </div>
            <div className="ref-inline-form">
              <label htmlFor="gc-amount">Or enter an amount</label>
              <div>
                <input id="gc-amount" type="number" inputMode="numeric" value={amount}
                       min={config?.min_amount} max={config?.max_amount}
                       onChange={(e) => { setAmount(e.target.value); setBuyError(""); }} />
              </div>
            </div>
            <p className="ref-small">
              Valid for {config ? Math.round(config.valid_days / 30) : 12} months from purchase. Comes with a code and a 6 digit PIN.
            </p>
            <button type="button" className="ref-btn gc-buy" onClick={buy} disabled={buying || !signedIn}>
              {buying ? "Please wait..." : `Pay Rs.${Number(amount) || 0}`}
            </button>
            {buyError && <p className="referral-error">{buyError}</p>}
          </div>

          <div className="ref-card">
            <h3 className="section-title">Redeem a Gift Card</h3>
            <p className="ref-small">Got a gift card? Enter its code and PIN to add the money to your wallet.</p>
            <form className="gc-redeem" onSubmit={(e) => { e.preventDefault(); redeem(code, pin); }}>
              <input value={code} placeholder="Gift card code" aria-label="Gift card code"
                     onChange={(e) => { setCode(e.target.value.toUpperCase()); setRedeemMsg(null); }} />
              <input value={pin} placeholder="PIN" aria-label="PIN" inputMode="numeric" maxLength={6}
                     type="password" autoComplete="off"
                     onChange={(e) => { setPin(e.target.value.replace(/\D/g, "")); setRedeemMsg(null); }} />
              <button className="ref-btn" disabled={redeeming}>{redeeming ? "Adding..." : "Add to Wallet"}</button>
            </form>
            {redeemMsg && <p className={redeemMsg.ok ? "ref-ok" : "referral-error"}>{redeemMsg.text}</p>}
            <p className="ref-small">Use your wallet on any order at checkout. See it on <Link to="/referral">Refer & Earn</Link>.</p>
          </div>

          {newCard && (
            <div className="ref-card ref-wide">
              <h3 className="section-title">Your New Gift Card</h3>
              <p className="ref-small">Keep the code and PIN safe: anyone who has both can use the card.</p>
              <GiftCard card={newCard} onCopy={copy} onRedeem={redeem} busy={redeeming} />
            </div>
          )}

          {otherCards.length > 0 && (
            <div className="ref-card ref-wide">
              <h3 className="section-title">Gift Cards You Bought</h3>
              <div className="gc-list">
                {otherCards.map((c) => (
                  <GiftCard key={c.code} card={c} onCopy={copy} onRedeem={redeem} busy={redeeming} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

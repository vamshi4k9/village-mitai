import React, { useState } from "react";
import axios from "axios";
import { API_BASE_URL, SESSION_TOKEN } from "../constants";

// "1234567890123456" -> "1234 5678 9012 3456"
export const formatGiftCode = (code) =>
  String(code || "").replace(/[^0-9A-Za-z]/g, "").toUpperCase().slice(0, 16).replace(/(.{4})(?=.)/g, "$1 ");

// Card number and PIN, added to the signed-in customer's wallet.
// The PIN is a text field drawn as dots (not type="password"), so the
// browser does not fill a saved login into the form.
export default function GiftCardRedeemForm({ onRedeemed, compact = false }) {
  const [code, setCode] = useState("");
  const [pin, setPin] = useState("");
  const [showPin, setShowPin] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  const rawCode = code.replace(/\s/g, "");
  const ready = rawCode.length >= 10 && pin.length === 6;

  const submit = async (e) => {
    e.preventDefault();
    if (!ready) {
      setMsg({ ok: false, text: "Enter the 16 digit card number and the 6 digit PIN" });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const res = await axios.post(`${API_BASE_URL}/wallet/redeem-voucher/`, { code: rawCode, pin }, SESSION_TOKEN);
      setMsg({ ok: true, text: res.data.message });
      setCode("");
      setPin("");
      setShowPin(false);
      onRedeemed && onRedeemed(res.data);
    } catch (err) {
      setMsg({ ok: false, text: err.response?.data?.error || "Could not add the gift card" });
    }
    setBusy(false);
  };

  return (
    <form className={`gc-redeem-form ${compact ? "compact" : ""}`} onSubmit={submit} autoComplete="off" noValidate>
      <div className="gc-input-group">
        <label htmlFor="gc-redeem-code">Gift card number</label>
        <div className="gc-input-wrap">
          <i className="bi bi-credit-card-2-front" aria-hidden="true"></i>
          <input id="gc-redeem-code" name="gc-redeem-code" className="gc-input gc-code-input"
                 value={code} placeholder="0000 0000 0000 0000" inputMode="numeric"
                 autoComplete="off" autoCorrect="off" spellCheck={false} maxLength={19}
                 onChange={(e) => { setCode(formatGiftCode(e.target.value)); setMsg(null); }} />
        </div>
      </div>

      <div className="gc-input-row">
        <div className="gc-input-group">
          <label htmlFor="gc-redeem-pin">PIN</label>
          <div className="gc-input-wrap">
            <i className="bi bi-lock" aria-hidden="true"></i>
            <input id="gc-redeem-pin" name="gc-redeem-pin" className={`gc-input gc-pin-input ${showPin ? "" : "masked"}`}
                   value={pin} placeholder="6 digits" inputMode="numeric"
                   autoComplete="off" autoCorrect="off" spellCheck={false} maxLength={6}
                   onChange={(e) => { setPin(e.target.value.replace(/\D/g, "").slice(0, 6)); setMsg(null); }} />
            <button type="button" className="gc-eye" onClick={() => setShowPin((s) => !s)}
                    aria-label={showPin ? "Hide PIN" : "Show PIN"} title={showPin ? "Hide PIN" : "Show PIN"}>
              <i className={`bi ${showPin ? "bi-eye-slash" : "bi-eye"}`} aria-hidden="true"></i>
            </button>
          </div>
        </div>
        <button className="ref-btn gc-redeem-btn" disabled={busy || !ready}>
          {busy ? "Adding..." : "Add to Wallet"}
        </button>
      </div>

      {msg && <p className={msg.ok ? "ref-ok" : "referral-error"}>{msg.text}</p>}
    </form>
  );
}

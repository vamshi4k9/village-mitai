import React, { useEffect, useState } from "react";
import axios from "axios";
import { API_BASE_URL, SESSION_TOKEN } from "../constants";
import { onAskForReferral } from "../utils/referral";
// same popup look as the other popups on the site
import "../styles/OrderStatus.css";
import "../styles/Referral.css";

// Shown once, right after someone signs in with a brand new account:
// "Were you referred by a friend?" They can enter the code or skip.
export default function ReferralPrompt() {
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  useEffect(() => onAskForReferral(() => {
    setCode("");
    setError("");
    setDone("");
    setOpen(true);
  }), []);

  if (!open) return null;

  const submit = async (e) => {
    e.preventDefault();
    if (!code.trim()) {
      setError("Enter the referral code, or tap Skip");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await axios.post(`${API_BASE_URL}/referral/apply/`, { code: code.trim() }, SESSION_TOKEN);
      setDone(res.data.message);
    } catch (err) {
      setError(err.response?.data?.error || "Could not add the code. Please try again.");
    }
    setBusy(false);
  };

  return (
    <div className="popup-overlay" onClick={busy ? undefined : () => setOpen(false)}>
      <div className="popup-card referral-prompt" onClick={(e) => e.stopPropagation()}>
        <i className="bi bi-gift referral-prompt-icon" aria-hidden="true"></i>
        {done ? (
          <>
            <h3>Welcome to Village Mitai!</h3>
            <p className="referral-prompt-text">{done}</p>
            <div className="popup-actions">
              <button className="popup-btn popup-btn-danger" onClick={() => setOpen(false)}>Start Shopping</button>
            </div>
          </>
        ) : (
          <form onSubmit={submit}>
            <h3>Were you referred by a friend?</h3>
            <p className="referral-prompt-text">
              Enter their referral code. You can only add it now, before your first order.
            </p>
            <input
              className="referral-input"
              type="text"
              placeholder="Referral code"
              value={code}
              onChange={(e) => {
                setCode(e.target.value.toUpperCase());
                setError("");
              }}
              autoFocus
            />
            {error && <p className="referral-error">{error}</p>}
            <div className="popup-actions">
              <button type="button" className="popup-btn popup-btn-secondary" disabled={busy} onClick={() => setOpen(false)}>
                Skip
              </button>
              <button type="submit" className="popup-btn popup-btn-danger" disabled={busy}>
                {busy ? "Adding..." : "Add Code"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

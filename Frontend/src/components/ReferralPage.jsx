import React, { useCallback, useContext, useEffect, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { API_BASE_URL, SESSION_TOKEN } from "../constants";
import { getValidAccessToken } from "../utils/auth";
import { formatRs } from "../utils/orderTotals";
import { referralLink } from "../utils/referral";
import { CartContext } from "./CartContext";
import GoogleLoginButton from "./GoogleLoginButton";
import "../styles/Referral.css";

const formatDate = (value) =>
  value ? new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "";

// Offers running now: what a customer earns for each friend they refer
function CampaignCard({ campaign }) {
  const scope = [...campaign.categories, ...campaign.items];
  return (
    <div className="ref-campaign">
      <span className="ref-badge">
        <i className="bi bi-stars" aria-hidden="true"></i> Running now
      </span>
      <h3>{campaign.name}</h3>
      <p className="ref-reward">
        <i className={`bi ${campaign.reward_type === "money" ? "bi-cash-coin" : "bi-box2-heart"}`} aria-hidden="true"></i>
        {campaign.reward_type === "money"
          ? `Get Rs.${Number(campaign.reward_amount).toFixed(0)} off`
          : `Get ${campaign.reward_weight === "1000" ? "1 kg" : `${campaign.reward_weight} g`} free sweets`}
        {" "}for every friend who orders
      </p>
      {campaign.description && <p className="ref-desc">{campaign.description}</p>}
      <p className="ref-scope">
        {campaign.reward_type === "money" ? "Use it on: " : "Pick from: "}
        {scope.length ? scope.join(", ") : "any item"}
      </p>
      {campaign.ends_at && <p className="ref-small">Offer ends {formatDate(campaign.ends_at)}</p>}
    </div>
  );
}

export default function ReferralPage() {
  const { triggerToast } = useContext(CartContext);
  const [campaigns, setCampaigns] = useState([]);
  const [wallet, setWallet] = useState(null);
  const [needsLogin, setNeedsLogin] = useState(false);
  const [loginError, setLoginError] = useState("");
  const [voucher, setVoucher] = useState("");
  const [voucherPin, setVoucherPin] = useState("");
  const [voucherMsg, setVoucherMsg] = useState(null);
  const [friendCode, setFriendCode] = useState("");
  const [friendMsg, setFriendMsg] = useState(null);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    axios.get(`${API_BASE_URL}/referral/campaigns/`)
      .then((res) => setCampaigns(res.data))
      .catch((err) => console.error("Failed to load referral offers", err));
  }, []);

  const loadWallet = useCallback(async () => {
    const token = await getValidAccessToken();
    if (!token) {
      setNeedsLogin(true);
      return;
    }
    try {
      const res = await axios.get(`${API_BASE_URL}/wallet/`, SESSION_TOKEN);
      setWallet(res.data);
      setNeedsLogin(false);
    } catch (err) {
      setNeedsLogin(err.response?.status === 401);
    }
  }, []);

  useEffect(() => {
    loadWallet();
  }, [loadWallet]);

  const link = wallet ? referralLink(wallet.referral_code) : "";

  const copy = async (text, what) => {
    try {
      await navigator.clipboard.writeText(text);
      triggerToast(`${what} copied`, 1500);
    } catch {
      triggerToast("Could not copy. Please copy it by hand.", 2000);
    }
  };

  const share = async () => {
    const text = `Try Village Mitai's sweets! Sign up with my code ${wallet.referral_code}: ${link}`;
    if (navigator.share) {
      try {
        await navigator.share({ title: "Village Mitai", text, url: link });
      } catch {
        /* closed the share sheet */
      }
    } else {
      window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener");
    }
  };

  const redeemVoucher = async (e) => {
    e.preventDefault();
    if (!voucher.trim() || !voucherPin.trim()) {
      setVoucherMsg({ ok: false, text: "Enter the gift card code and PIN" });
      return;
    }
    setBusy("voucher");
    try {
      const res = await axios.post(`${API_BASE_URL}/wallet/redeem-voucher/`, { code: voucher.trim(), pin: voucherPin.trim() }, SESSION_TOKEN);
      setVoucherMsg({ ok: true, text: res.data.message });
      setVoucher("");
      setVoucherPin("");
      loadWallet();
    } catch (err) {
      setVoucherMsg({ ok: false, text: err.response?.data?.error || "Could not add the voucher" });
    }
    setBusy("");
  };

  const applyFriendCode = async (e) => {
    e.preventDefault();
    if (!friendCode.trim()) return;
    setBusy("friend");
    try {
      const res = await axios.post(`${API_BASE_URL}/referral/apply/`, { code: friendCode.trim() }, SESSION_TOKEN);
      setFriendMsg({ ok: true, text: res.data.message });
      loadWallet();
    } catch (err) {
      setFriendMsg({ ok: false, text: err.response?.data?.error || "Could not add the code" });
    }
    setBusy("");
  };

  return (
    <div className="ref-page">
      <div className="ref-hero">
        <h1 className="page-title">Refer & Earn</h1>
        <p>Share your code. When a friend's first order is delivered, you get a reward in your wallet.</p>
      </div>

      {campaigns.length > 0 ? (
        <div className="ref-campaigns">
          {campaigns.map((c) => <CampaignCard key={c.id} campaign={c} />)}
        </div>
      ) : (
        <div className="ref-card ref-muted">No referral offer is running right now. Check back soon!</div>
      )}

      <ol className="ref-steps">
        <li><i className="bi bi-share" aria-hidden="true"></i><span>Share your code or link with friends</span></li>
        <li><i className="bi bi-person-plus" aria-hidden="true"></i><span>They sign up with your code</span></li>
        <li><i className="bi bi-truck" aria-hidden="true"></i><span>Their first order is delivered</span></li>
        <li><i className="bi bi-gift" aria-hidden="true"></i><span>Your reward lands in your wallet</span></li>
      </ol>

      {needsLogin ? (
        <div className="ref-card ref-center">
          <p>Sign in to get your referral code and see your wallet.</p>
          <GoogleLoginButton
            onLogin={() => {
              setLoginError("");
              loadWallet();
            }}
            onError={setLoginError}
          />
          {loginError && <p className="referral-error">{loginError}</p>}
        </div>
      ) : !wallet ? (
        <div className="ref-card ref-muted">Loading your wallet...</div>
      ) : (
        <div className="ref-grid">
          <div className="ref-card">
            <h3 className="section-title">Your Referral Code</h3>
            <div className="ref-code-row">
              <span className="ref-code">{wallet.referral_code}</span>
              <button type="button" className="ref-btn secondary" onClick={() => copy(wallet.referral_code, "Code")}>
                <i className="bi bi-copy" aria-hidden="true"></i> Copy
              </button>
            </div>
            <div className="ref-link-row">
              <input readOnly value={link} aria-label="Your referral link" onFocus={(e) => e.target.select()} />
              <button type="button" className="ref-btn secondary" onClick={() => copy(link, "Link")}>Copy Link</button>
            </div>
            <button type="button" className="ref-btn" onClick={share}>
              <i className="bi bi-whatsapp" aria-hidden="true"></i> Share with Friends
            </button>

            {wallet.referred_by && <p className="ref-small">You joined through {wallet.referred_by}.</p>}
            {wallet.can_enter_referral && (
              <form className="ref-inline-form" onSubmit={applyFriendCode}>
                <label htmlFor="friend-code">Were you referred? Add your friend's code before your first order.</label>
                <div>
                  <input id="friend-code" value={friendCode} placeholder="Friend's code"
                         onChange={(e) => { setFriendCode(e.target.value.toUpperCase()); setFriendMsg(null); }} />
                  <button className="ref-btn secondary" disabled={busy === "friend"}>Add</button>
                </div>
                {friendMsg && <p className={friendMsg.ok ? "ref-ok" : "referral-error"}>{friendMsg.text}</p>}
              </form>
            )}
          </div>

          <div className="ref-card">
            <h3 className="section-title">Wallet</h3>
            <p className="ref-balance">{formatRs(wallet.balance)}</p>
            <p className="ref-small">Use your wallet balance on any order at checkout.</p>
            <form className="ref-inline-form" onSubmit={redeemVoucher}>
              <label htmlFor="voucher-code">
                Have a gift card? <Link to="/gift-cards">Buy one for a friend</Link>
              </label>
              <div>
                <input id="voucher-code" value={voucher} placeholder="Gift card code"
                       onChange={(e) => { setVoucher(e.target.value.toUpperCase()); setVoucherMsg(null); }} />
                <input value={voucherPin} placeholder="PIN" aria-label="Gift card PIN" type="password"
                       inputMode="numeric" maxLength={6} autoComplete="off" style={{ maxWidth: 90 }}
                       onChange={(e) => { setVoucherPin(e.target.value.replace(/\D/g, "")); setVoucherMsg(null); }} />
                <button className="ref-btn secondary" disabled={busy === "voucher"}>Add to Wallet</button>
              </div>
              {voucherMsg && <p className={voucherMsg.ok ? "ref-ok" : "referral-error"}>{voucherMsg.text}</p>}
            </form>
          </div>

          <div className="ref-card ref-wide">
            <h3 className="section-title">Rewards to Claim ({wallet.rewards.length})</h3>
            {wallet.rewards.length === 0 ? (
              <p className="ref-muted">No rewards yet. Share your code to earn one!</p>
            ) : (
              <>
                <ul className="ref-rewards">
                  {wallet.rewards.map((r) => (
                    <li key={r.id}>
                      <i className={`bi ${r.reward_type === "money" ? "bi-cash-coin" : "bi-box2-heart"}`} aria-hidden="true"></i>
                      <div>
                        <strong>{r.text}</strong>
                        <span className="ref-small">{r.note} · {formatDate(r.earned_at)}</span>
                      </div>
                    </li>
                  ))}
                </ul>
                <p className="ref-small">
                  Claim your rewards at <Link to="/precheckout">checkout</Link>: pick your free item, or take the money off.
                </p>
              </>
            )}
          </div>

          <div className="ref-card">
            <h3 className="section-title">Friends You Referred ({wallet.referrals.length})</h3>
            {wallet.referrals.length === 0 ? (
              <p className="ref-muted">Nobody yet.</p>
            ) : (
              <ul className="ref-list">
                {wallet.referrals.map((f, i) => (
                  <li key={i}>
                    <span>{f.name}<span className="ref-small"> · joined {formatDate(f.joined_at)}</span></span>
                    <span className={`ref-status ${f.rewarded ? "done" : ""}`}>
                      {f.rewarded ? "Reward earned" : "Waiting for first delivery"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="ref-card">
            <h3 className="section-title">Wallet History</h3>
            {wallet.history.length === 0 ? (
              <p className="ref-muted">Nothing yet.</p>
            ) : (
              <ul className="ref-list">
                {wallet.history.map((h) => (
                  <li key={h.id}>
                    <span>
                      {h.text}
                      <span className="ref-small">
                        {" "}· {formatDate(h.created_at)}
                        {h.claimed_on && ` · claimed on ${h.claimed_on}`}
                      </span>
                    </span>
                    {!h.is_reward && (
                      <span className={Number(h.amount) >= 0 ? "ref-plus" : "ref-minus"}>
                        {Number(h.amount) >= 0 ? "+" : "-"} {formatRs(Math.abs(Number(h.amount)))}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

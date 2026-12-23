// Referral code from a shared link (?ref=CODE), kept until the visitor signs
// up or signs in for the first time, when it is sent along.
const KEY = "referral_code";
const ASK_EVENT = "vm:ask-referral";

export const captureReferralFromUrl = (search) => {
  const code = new URLSearchParams(search).get("ref");
  if (code && /^[A-Za-z0-9]{4,12}$/.test(code)) {
    localStorage.setItem(KEY, code.toUpperCase());
  }
};

export const getStoredReferral = () => localStorage.getItem(KEY) || "";

export const clearStoredReferral = () => localStorage.removeItem(KEY);

export const referralLink = (code) => `${window.location.origin}/?ref=${encodeURIComponent(code)}`;

// first sign-in with a new account: open the "Have a referral code?" prompt
export const askForReferral = () => window.dispatchEvent(new Event(ASK_EVENT));

export const onAskForReferral = (handler) => {
  window.addEventListener(ASK_EVENT, handler);
  return () => window.removeEventListener(ASK_EVENT, handler);
};

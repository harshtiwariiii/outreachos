export const STAGES = ["awareness", "interest", "consideration", "decision"];

export const STAGE_LABEL = {
  awareness: "Awareness",
  interest: "Interest",
  consideration: "Consideration",
  decision: "Decision",
};

export const PERSONA_LABEL = {
  economic_buyer: "Economic buyer",
  champion: "Champion",
  influencer: "Influencer",
  user: "User",
  blocker: "Blocker",
};

export const SIGNAL_LABEL = {
  funding_round: "Funding round",
  hiring_trend: "Hiring trend",
  tech_stack_change: "Tech stack change",
  leadership_change: "Leadership change",
  competitor_mention: "Competitor evaluation",
  website_visit: "Website visit",
  content_engagement: "Content engagement",
  product_launch: "Product launch",
  expansion: "Market expansion",
  other: "Other",
};

export const ENGINE_LABEL = { llm: "AI", heuristic: "Rules", mixed: "AI + rules" };

export const EMAIL_STATUS_LABEL = {
  draft: "Draft",
  approved: "Approved",
  sent: "Sent",
  replied: "Replied",
  meeting_booked: "Meeting booked",
  no_reply: "No reply",
  bounced: "Bounced",
};

// Statuses an email reaches after it was sent
export const OUTCOMES = ["replied", "meeting_booked", "no_reply", "bounced"];

export const pct = (rate) => (rate === null || rate === undefined ? "—" : `${Math.round(rate * 100)}%`);

const rtf = typeof Intl !== "undefined" ? new Intl.RelativeTimeFormat("en", { numeric: "auto" }) : null;

export function timeAgo(value) {
  if (!value) return "—";
  const diff = (new Date(value).getTime() - Date.now()) / 1000;
  const abs = Math.abs(diff);
  const units = [
    ["year", 31536000],
    ["month", 2592000],
    ["week", 604800],
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  for (const [unit, secs] of units) {
    if (abs >= secs) return rtf ? rtf.format(Math.round(diff / secs), unit) : `${Math.round(abs / secs)} ${unit}s`;
  }
  return "just now";
}

export function formatDate(value) {
  if (!value) return "—";
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function shortDate(value) {
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export const fmt = (n, digits = 0) =>
  n === null || n === undefined ? "—" : Number(n).toLocaleString(undefined, { maximumFractionDigits: digits });

// Intent tier used for the score colour. Kept separate from stage so the
// "hot" threshold can be tuned on the backend.
export function scoreTier(score, hot = 70) {
  if (score === null || score === undefined) return "none";
  if (score >= hot) return "hot";
  if (score >= 40) return "warm";
  return "cold";
}

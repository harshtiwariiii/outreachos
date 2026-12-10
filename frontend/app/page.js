"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { fmt, pct, timeAgo } from "@/lib/format";
import { useMe } from "@/lib/user";
import { BarList, RateByStage, SplitBar, StageFunnel, TrendChart } from "@/components/charts";
import {
  IconArrowRight, IconBolt, IconBuilding, IconClock, IconDownload, IconFlame, IconMail,
  IconRadar, IconRefresh, IconReply, IconSend, IconSparkle, IconTarget,
} from "@/components/Icons";
import {
  Button, EmptyState, ErrorBanner, PriorityTag, ScoreBadge, Skeleton, StageBadge, useAction, useLoad,
} from "@/components/ui";

const ACTIVITY_ICON = {
  signal: [IconRadar, ""],
  analysis: [IconSparkle, ""],
  email_drafted: [IconMail, "neutral"],
  email_sent: [IconSend, "good"],
  email_replied: [IconReply, "good"],
  account: [IconBuilding, "neutral"],
};

function Kpi({ label, value, sub, icon: Icon, accent }) {
  return (
    <div className={`card kpi ${accent ? "kpi-accent" : ""}`}>
      <div className="kpi-label">{Icon && <Icon width={14} height={14} />}{label}</div>
      <div className="kpi-value tabular">{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="stack">
      <div className="grid grid-kpi">{[1, 2, 3, 4, 5].map((i) => <div key={i} className="card kpi"><Skeleton height={12} width="60%" /><Skeleton height={28} width="40%" style={{ marginTop: 10 }} /></div>)}</div>
      <div className="grid grid-3-1"><div className="card card-pad"><Skeleton height={220} /></div><div className="card card-pad"><Skeleton height={220} /></div></div>
    </div>
  );
}

export default function DashboardPage() {
  const router = useRouter();
  const me = useMe();
  const [scope, setScope] = useState("");
  const { data, error, loading, reload } = useLoad(() => api.dashboard({ owner: scope }), [scope]);
  const { busy, run } = useAction();
  const findSignals = () =>
    run("signals", () => api.refreshAllSignals({ owner: scope }), (r) =>
      r.added ? `Found ${r.added} new signal(s) across ${r.accounts} account(s) – re-score to update intent` : "No new signals found"
    ).then(reload);

  const seed = () => run("seed", () => api.seed(), (r) => `Loaded ${r.created} demo accounts`).then(reload);
  const analyzeStale = () =>
    run("analyze", () => api.analyzeAll({ only_stale: true }), (r) =>
      r.analyzed ? `Re-scored ${r.analyzed} account(s)` : "Every account is already up to date"
    ).then(reload);

  const head = (
    <div className="page-head">
      <div>
        <h1>Pipeline overview</h1>
        <p>Live buyer intent, AI research and outreach across {scope ? "your" : "every tracked"} account{scope ? "s" : ""}.</p>
      </div>
      {(data?.accounts > 0 || scope) && (
        <div className="actions">
          {me && me.id !== null && (
            <div className="segmented" role="group" aria-label="Whose accounts">
              <button type="button" className={!scope ? "on" : ""} onClick={() => setScope("")}>All accounts</button>
              <button type="button" className={scope === "me" ? "on" : ""} onClick={() => setScope("me")}>My accounts</button>
            </div>
          )}
          <Button icon={IconRadar} busy={busy === "signals"} onClick={findSignals}>Find new signals</Button>
          <Button icon={IconDownload} busy={busy === "export"} onClick={() => run("export", api.downloadExport, "Export downloaded")}>Export CSV</Button>
          <Button icon={IconRefresh} busy={busy === "analyze"} onClick={analyzeStale}>Re-score stale accounts</Button>
          <Link className="btn btn-primary" href="/accounts?new=1"><IconBuilding /> Add account</Link>
        </div>
      )}
    </div>
  );

  if (!data) {
    return (
      <div className="page">
        {head}
        <ErrorBanner error={error} onRetry={reload} />
        {loading && <DashboardSkeleton />}
      </div>
    );
  }

  if (data.accounts === 0 && scope) {
    return (
      <div className="page">
        {head}
        <div className="card"><EmptyState icon={IconBuilding} title="No accounts assigned to you">Ask an admin to assign accounts, or add one — new accounts you create are yours.</EmptyState></div>
      </div>
    );
  }

  if (data.accounts === 0) {
    return (
      <div className="page">
        {head}
        <div className="card">
          <EmptyState
            icon={IconTarget}
            title="Your pipeline is empty"
            action={
              <div className="actions" style={{ justifyContent: "center" }}>
                <Button variant="primary" icon={IconSparkle} busy={busy === "seed"} onClick={seed}>Load demo data</Button>
                <Link className="btn" href="/accounts?new=1">Add your first account</Link>
              </div>
            }
          >
            Load six fictional demo accounts to see the full workflow — signals, AI scoring and
            drafted outreach — or add a real account to get started.
          </EmptyState>
        </div>
      </div>
    );
  }

  const roi = data.roi;
  const results = data.outreach_results;
  const pipe = data.email_pipeline;

  return (
    <div className="page">
      {head}
      <ErrorBanner error={error} onRetry={reload} />
      <div className={`stack ${loading ? "loading-frame" : ""}`}>
        <div className="grid grid-kpi">
          <Kpi
            accent icon={IconClock} label="Rep time saved (est.)" value={`${fmt(roi.hours_saved, 1)} h`}
            sub={`${roi.research_runs} analyses × ${roi.minutes_per_research}m + ${roi.emails_generated} emails × ${roi.minutes_per_email}m`}
          />
          <Kpi icon={IconBuilding} label="Accounts tracked" value={fmt(data.accounts)} sub={`${data.analyzed_accounts} scored · ${data.contacts} contacts`} />
          <Kpi icon={IconTarget} label="Avg. intent score" value={data.avg_intent_score ?? "—"} sub="across scored accounts" />
          <Kpi icon={IconFlame} label="Hot accounts" value={fmt(data.hot_accounts)} sub={`intent score ≥ ${data.hot_threshold}`} />
          <Kpi icon={IconSend} label="Emails sent" value={fmt(data.emails_sent)} sub={`${data.emails} drafted in total`} />
          <Kpi icon={IconReply} label="Reply rate" value={pct(results.reply_rate)}
            sub={results.delivered ? `${results.replied} of ${results.delivered} delivered · ${results.meetings} meeting(s)` : "no emails delivered yet"} />
        </div>

        <div className="grid grid-3-1">
          <section className="card">
            <div className="card-head">
              <h2>Next best actions</h2>
              <span className="hint">Prioritised by urgency, then intent</span>
            </div>
            <div className="card-body">
              {data.action_queue.length === 0 ? (
                <EmptyState icon={IconBolt} title="Nothing urgent">All accounts are being nurtured. New signals will surface work here.</EmptyState>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr><th>Account</th><th>Intent</th><th>Next action</th><th>Priority</th><th /></tr>
                    </thead>
                    <tbody>
                      {data.action_queue.map((item) => (
                        <tr key={item.account_id} className="clickable" onClick={() => router.push(`/accounts/${item.account_id}`)}>
                          <td>
                            <div className="cell-title">{item.account_name}</div>
                            <div className="cell-sub"><StageBadge stage={item.stage} /></div>
                          </td>
                          <td><ScoreBadge score={item.intent_score} hot={data.hot_threshold} /></td>
                          <td>
                            <div style={{ fontWeight: 560 }}>{item.next_action.label}</div>
                            <div className="cell-sub">{item.next_action.detail}</div>
                          </td>
                          <td><PriorityTag priority={item.next_action.priority} /></td>
                          <td className="num"><IconArrowRight width={16} height={16} className="subtle" /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>

          <div className="stack">
            <section className="card">
              <div className="card-head"><h2>Buying stage</h2><span className="hint">{data.analyzed_accounts} scored</span></div>
              <div className="card-body">
                <StageFunnel distribution={data.stage_distribution} onSelect={(s) => router.push(`/accounts?stage=${s}`)} />
                <p className="small subtle" style={{ marginTop: 14 }}>Click a stage to see its accounts.</p>
              </div>
            </section>
            <section className="card">
              <div className="card-head"><h2>Outreach pipeline</h2><Link href="/outreach" className="small">Open outbox</Link></div>
              <div className="card-body">
                <SplitBar
                  parts={[
                    { label: "Draft", value: pipe.draft, color: "var(--stage-1)" },
                    { label: "Approved", value: pipe.approved, color: "var(--stage-2)" },
                    { label: "Awaiting reply", value: pipe.sent, color: "var(--stage-3)" },
                    { label: "Replied", value: pipe.replied + pipe.meeting_booked, color: "var(--stage-4)" },
                    { label: "No reply / bounced", value: pipe.no_reply + pipe.bounced, color: "var(--chart-neutral)" },
                  ]}
                />
              </div>
            </section>
          </div>
        </div>

        <div className="grid grid-3-1">
          <section className="card">
            <div className="card-head"><h2>Weekly activity</h2><span className="hint">Last 8 weeks</span></div>
            <div className="card-body">
              <TrendChart
                points={data.weekly}
                series={[
                  { key: "signals", label: "Buyer signals", short: "signals", color: "var(--series-1)" },
                  { key: "analyses", label: "AI analyses", short: "analyses", color: "var(--series-2)" },
                  { key: "emails_sent", label: "Emails sent", short: "sent", color: "var(--series-3)" },
                ]}
              />
            </div>
          </section>
          <div className="stack">
            <section className="card">
              <div className="card-head"><h2>Signals by type</h2><span className="hint">{data.signals} total</span></div>
              <div className="card-body">
                {data.signal_mix.length ? (
                  <BarList items={data.signal_mix.slice(0, 6).map((m) => ({ key: m.type, label: m.label, value: m.count }))} valueLabel="signals" />
                ) : (
                  <p className="muted small">No signals logged yet.</p>
                )}
              </div>
            </section>
          </div>
        </div>

        <div className="grid grid-3-1">
          <section className="card">
            <div className="card-head">
              <h2>Does the intent score predict replies?</h2>
              <span className="hint">Reply rate by score when each email was sent</span>
            </div>
            <div className="card-body">
              {results.scored_sends === 0 ? (
                <p className="muted small">Mark sent emails as replied, meeting booked or no reply, and this chart shows whether high-intent accounts really answer more often.</p>
              ) : (
                <>
                  <RateByStage bands={results.by_score} />
                  <p className="small subtle" style={{ marginTop: 14 }}>
                    Based on {results.scored_sends} delivered email{results.scored_sends === 1 ? "" : "s"}.
                    {results.scored_sends < 30 && " Too few to draw conclusions yet — the pattern becomes meaningful after about 30 sends."}
                  </p>
                </>
              )}
            </div>
          </section>
          <section className="card">
            <div className="card-head"><h2>Outreach results</h2><Link href="/outreach" className="small">Open outbox</Link></div>
            <div className="card-body">
              <dl className="kv">
                <dt>Delivered</dt><dd className="tabular">{results.delivered}</dd>
                <dt>Replies</dt><dd className="tabular">{results.replied} <span className="subtle">({pct(results.reply_rate)})</span></dd>
                <dt>Meetings</dt><dd className="tabular">{results.meetings} <span className="subtle">({pct(results.meeting_rate)})</span></dd>
                <dt>Bounced</dt><dd className="tabular">{results.bounced}</dd>
              </dl>
            </div>
          </section>
        </div>

        <div className="grid grid-2">
          <section className="card">
            <div className="card-head"><h2>Highest intent</h2><Link href="/accounts" className="small">All accounts</Link></div>
            <div className="card-body">
              <div className="list">
                {data.top_accounts.map((a, i) => (
                  <Link key={a.id} href={`/accounts/${a.id}`} className="list-item" style={{ color: "inherit", textDecoration: "none" }}>
                    <span className="subtle tabular" style={{ width: 16, paddingTop: 2 }}>{i + 1}</span>
                    <div className="grow">
                      <div className="cell-title truncate">{a.name}</div>
                      <div className="cell-sub truncate">{[a.industry, a.size && `${a.size} employees`, a.location].filter(Boolean).join(" · ")}</div>
                    </div>
                    <StageBadge stage={a.stage} />
                    <ScoreBadge score={a.intent_score} hot={data.hot_threshold} />
                  </Link>
                ))}
              </div>
            </div>
          </section>
          <section className="card">
            <div className="card-head"><h2>Recent activity</h2></div>
            <div className="card-body">
              <div className="list">
                {data.activity.map((ev, i) => {
                  const [Icon, tone] = ACTIVITY_ICON[ev.kind] || ACTIVITY_ICON.account;
                  return (
                    <div key={i} className="list-item">
                      <div className={`icon-chip ${tone}`}><Icon /></div>
                      <div className="grow">
                        <div className="truncate"><Link href={`/accounts/${ev.account_id}`} style={{ fontWeight: 600, color: "var(--text)" }}>{ev.account_name}</Link></div>
                        <div className="cell-sub truncate">{ev.text}</div>
                      </div>
                      <span className="small subtle nowrap">{timeAgo(ev.at)}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

async function runIntentWorkflow() {
  const payload = {
    account_profile: {
      name: "Acme Corp",
      industry: "B2B SaaS",
      size: "200-500",
    },
    signals: {
      triggers: [
        { type: "funding_round", detail: "Series B last month" },
        { type: "hiring_trend", detail: "Hiring 5+ SDRs" },
        { type: "tech_stack_change", detail: "Evaluating new sales engagement tools" },
      ],
    },
  };

  const res = await fetch("http://localhost:8000/api/intent/workflow", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
  });

  if (!res.ok) {
    return null;
  }

  return res.json();
}

export default async function IntentDashboardPage() {
  const result = await runIntentWorkflow();

  return (
    <main>
      <h1>Live Intent Dashboard (Prototype)</h1>
      {!result ? (
        <p>Unable to load intent data. Ensure backend and Ollama are running.</p>
      ) : (
        <>
          <section>
            <h2>Account Research</h2>
            <p>{result.research.company_overview}</p>
            <p>
              <strong>ICP Fit Score:</strong> {result.research.icp_fit_score}
            </p>
            <h3>Key Pain Points</h3>
            <ul>
              {result.research.key_pain_points.map((p, idx) => (
                <li key={idx}>{p}</li>
              ))}
            </ul>
          </section>

          <section>
            <h2>Scoring</h2>
            <p>
              <strong>Intent Score:</strong> {result.scoring.intent_score}
            </p>
            <p>
              <strong>Stage:</strong> {result.scoring.stage}
            </p>
            <p>{result.scoring.reason}</p>
          </section>
        </>
      )}
    </main>
  );
}



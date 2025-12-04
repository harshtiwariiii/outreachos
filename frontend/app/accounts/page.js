async function fetchAccounts() {
  const res = await fetch("http://localhost:8000/api/accounts/", {
    cache: "no-store",
  });
  if (!res.ok) {
    return [];
  }
  return res.json();
}

export default async function AccountsPage() {
  const accounts = await fetchAccounts();

  return (
    <main>
      <h1>Accounts</h1>
      {accounts.length === 0 ? (
        <p>No accounts yet. Use the backend API or add a simple form to create some.</p>
      ) : (
        <ul>
          {accounts.map((a) => (
            <li key={a.id}>
              <strong>{a.name}</strong> – {a.industry} – {a.website}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}

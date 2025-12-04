import Link from "next/link";

export default function Home() {
  return (
    <main>
      <h1>OutreachOS Dashboard</h1>
      <p>Simple full-stack demo: backend + DB + AI + frontend.</p>
      <ul>
        <li><Link href="/accounts">View Accounts</Link></li>
        <li><Link href="/intent">Live Intent Dashboard (Prototype)</Link></li>
      </ul>
    </main>
  );
}

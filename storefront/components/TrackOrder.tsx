'use client';
import {useRef, useState, type FormEvent} from 'react';
import Link from 'next/link';
type Tracking = {reference: string; status: string; milestones: Array<{status: string; at: string|null}>};
async function call<T>(data: unknown): Promise<T> {
  const response = await fetch('/api/tracking', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data), cache: 'no-store'});
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || 'Unable to complete this request.');
  return body;
}
export default function TrackOrder({initialReference}: {initialReference: string}) {
  const [reference, setReference] = useState(initialReference), [tracking, setTracking] = useState<Tracking|null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const pending = useRef(false), resultHeading = useRef<HTMLHeadingElement>(null);
  async function work(fn: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true; setBusy(true); setError('');
    try {await fn();} catch(e) {setError(e instanceof Error ? e.message : 'Unable to complete request.');}
    finally {pending.current = false; setBusy(false);}
  }
  function reset() {setTracking(null); setError('');}
  async function track(e: FormEvent) {
    e.preventDefault(); reset();
    await work(async () => {setTracking(await call<Tracking>({reference: reference.trim().toUpperCase()})); requestAnimationFrame(() => resultHeading.current?.focus());});
  }
  return <section className="section tracking-section"><div className="container tracking-wrap">
    <p className="eyebrow">YOUR INQUIRY, AT A GLANCE</p><h1>Track My Order</h1>
    <p>Enter your RFQ reference to see its current status. No account is required.</p>
    <form className="tracking-form" onSubmit={track}><label htmlFor="rfq-reference">RFQ reference code</label>
      <div className="tracking-input-row"><input id="rfq-reference" required maxLength={16} pattern="[Rr][Ff][Qq]-[A-Fa-f0-9]{12}" placeholder="RFQ-012345ABCDEF" autoComplete="off" spellCheck={false}
        value={reference} disabled={busy} onChange={e => {setReference(e.target.value); reset();}}/>
        <button className="button button-primary" disabled={busy}>{busy ? 'Please wait…' : 'Track inquiry'}</button></div></form>
    {error && <p role="alert" className="tracking-error">{error}</p>}
    {tracking && <article className="tracking-result" aria-busy={busy}><p className="eyebrow">{tracking.reference}</p>
      <h2 ref={resultHeading} tabIndex={-1}>{tracking.status}</h2>
      <ol className="tracking-milestones" aria-label="Recorded progress">{tracking.milestones.map((step, i) => <li key={i} aria-current={i === tracking.milestones.length - 1 ? 'step' : undefined}>
        <strong>{step.status}</strong>{step.at && <time dateTime={step.at}>{new Date(step.at).toLocaleDateString('en-PH', {year: 'numeric', month: 'short', day: 'numeric'})}</time>}</li>)}</ol>
      <p className="form-note">Only recorded progress is shown. Accepting an inquiry creates a pending order; approval and fulfillment are separate steps.</p>
    </article>}
    <p className="form-note">Need help with a reference? <Link className="text-link" href="/contact">Contact Iraseth Pharma</Link>.</p>
  </div></section>;
}

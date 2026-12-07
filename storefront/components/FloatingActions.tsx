'use client';

import { useCart } from './CartProvider';

export default function FloatingActions() {
  const cart = useCart();
  const count = cart.items.reduce((total, item) => total + item.quantity, 0);
  return <aside className="floating-actions" aria-label="Quick actions">
      <button type="button" className="floating-cart" onClick={cart.open} aria-label={`Open My Order (${count} items)`} title="My Order">
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><circle cx="9" cy="20" r="1"/><circle cx="19" cy="20" r="1"/><path d="M2 3h2l2.7 12.2a2 2 0 0 0 2 1.6h9.5a2 2 0 0 0 2-1.6L22 7H5"/></svg>
        <span className="floating-label">My Order</span>
        {count > 0 && <span className="floating-count" aria-hidden="true">{count > 99 ? '99+' : count}</span>}
      </button>
  </aside>;
}

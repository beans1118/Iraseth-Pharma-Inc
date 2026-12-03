'use client';

import Link from 'next/link';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useCart } from './CartProvider';
import { replyTo, suggestions, welcome, type ChatReply } from '@/lib/chat';

type ChatMessage = { id: number; sender: 'assistant' | 'visitor'; text: string } & Partial<Omit<ChatReply, 'text'>>;

export default function FloatingActions() {
  const cart = useCart();
  const count = cart.items.reduce((total, item) => total + item.quantity, 0);
  const [chatOpen, setChatOpen] = useState(false);
  const [draft, setDraft] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([{ id: 0, sender: 'assistant', text: welcome, suggestions }]);
  const nextMessageId = useRef(1);
  const lastSubmission = useRef({ text: '', time: 0 });
  const widgetRef = useRef<HTMLDivElement>(null);
  const launcherRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const reduceMotion = useReducedMotion();

  function closeChat() {
    setChatOpen(false);
    launcherRef.current?.focus();
  }

  useEffect(() => {
    if (!chatOpen) return;
    inputRef.current?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') closeChat(); };
    const onOutsideClick = (event: MouseEvent) => {
      if (widgetRef.current && !widgetRef.current.contains(event.target as Node)) setChatOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onOutsideClick);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onOutsideClick);
    };
  }, [chatOpen]);

  useEffect(() => {
    if (chatOpen && transcriptRef.current) transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight;
  }, [chatOpen, messages]);

  function sendQuestion(value: string) {
    const question = value.trim().slice(0, 400);
    const now = Date.now();
    if (!question || (lastSubmission.current.text === question && now - lastSubmission.current.time < 600)) return;
    lastSubmission.current = { text: question, time: now };
    const visitor: ChatMessage = { id: nextMessageId.current++, sender: 'visitor', text: question };
    const response: ChatMessage = { id: nextMessageId.current++, sender: 'assistant', ...replyTo(question) };
    setMessages(previous => [...previous, visitor, response]);
    setDraft('');
    inputRef.current?.focus({ preventScroll: true });
  }

  function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    sendQuestion(draft);
  }

  return <div ref={widgetRef} className="floating-widget">
    <AnimatePresence>
      {chatOpen && <motion.section id="iraseth-chat" className={'chat-panel' + (messages.length === 1 ? ' chat-welcome' : '')} role="dialog" aria-modal="false" aria-labelledby="iraseth-chat-title"
        initial={{ opacity: 0, y: reduceMotion ? 0 : 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: reduceMotion ? 0 : 12 }} transition={{ duration: reduceMotion ? 0 : 0.16 }}>
        <div className="chat-top">
          <span className="chat-avatar" aria-hidden="true"><img src="/brand/logo-mark.png" alt="" width={32} height={32}/></span>
          <h2 id="iraseth-chat-title">Ask Iraseth</h2>
          <button type="button" className="chat-close" aria-label="Close conversation" onClick={closeChat}>&times;</button>
        </div>
        <div className="chat-transcript" ref={transcriptRef} role="log" aria-label="Conversation" aria-live="polite" aria-relevant="additions text">
          {messages.map((message, index) => <div key={message.id} className={'chat-message-row ' + (message.sender === 'visitor' ? 'from-visitor' : 'from-assistant')}>
            <div className="chat-message-content">
              <span className="sr-only">{message.sender === 'visitor' ? 'You' : 'Iraseth'}: </span>
              <div className="chat-bubble">
                <p>{message.text}</p>
                {message.href && <Link href={message.href} onClick={closeChat}>{message.action ?? 'Learn more'}</Link>}
              </div>
              {index === messages.length - 1 && message.suggestions && <div className="chat-suggestions" aria-label="Suggested replies">
                {message.suggestions.map(question => <button type="button" key={question} onClick={() => sendQuestion(question)}>{question}</button>)}
              </div>}
            </div>
          </div>)}
        </div>
        <div className="chat-bottom">
          <form className="chat-compose" onSubmit={submitQuestion}>
            <label htmlFor="iraseth-chat-message" className="sr-only">Your message</label>
            <textarea ref={inputRef} id="iraseth-chat-message" rows={1} maxLength={400} autoComplete="off" placeholder="Type your message..." value={draft}
              onChange={event => setDraft(event.target.value)}
              onKeyDown={event => {
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); sendQuestion(draft); }
              }}/>
            <button type="submit" disabled={!draft.trim()}>Send</button>
          </form>
          <p className="chat-note">Automated website guidance. For staff assistance, use verified order support. Please do not share medical details here.</p>
        </div>
      </motion.section>}
    </AnimatePresence>
    <aside className="floating-actions" aria-label="Quick actions">
      <button type="button" className="floating-message" ref={launcherRef} aria-controls="iraseth-chat" aria-label={chatOpen ? 'Close Ask Iraseth' : 'Open Ask Iraseth'} title="Ask Iraseth" aria-expanded={chatOpen} onClick={() => chatOpen ? closeChat() : setChatOpen(true)}>
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M20 11.5a7.8 7.8 0 0 1-8 7.5 9 9 0 0 1-4-.9L3.5 20l1.2-4.3A7.4 7.4 0 0 1 4 11.5 7.8 7.8 0 0 1 12 4a7.8 7.8 0 0 1 8 7.5Z"/><path d="M8.5 11.5h7"/></svg>
        <span className="floating-label">Ask Iraseth</span>
      </button>
      <button type="button" className="floating-cart" onClick={cart.open} aria-label={`Open My Order (${count} items)`} title="My Order">
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><circle cx="9" cy="20" r="1"/><circle cx="19" cy="20" r="1"/><path d="M2 3h2l2.7 12.2a2 2 0 0 0 2 1.6h9.5a2 2 0 0 0 2-1.6L22 7H5"/></svg>
        <span className="floating-label">My Order</span>
        {count > 0 && <span className="floating-count" aria-hidden="true">{count > 99 ? '99+' : count}</span>}
      </button>
    </aside>
  </div>;
}

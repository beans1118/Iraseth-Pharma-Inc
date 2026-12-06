import { company } from './content';

export type ChatReply = { text: string; href?: string; action?: string; suggestions: string[] };
export const welcome = 'Hi there! 👋 Welcome to Iraseth Pharma. How can I help you today?';
export const suggestions = ['Explore products', 'How do I place an order?', 'Track my order', 'Contact the team'];

// Website guidance only. No customer records, stock lookups or external chat service.
export function replyTo(message: string): ChatReply {
  const question = message.toLowerCase().trim();
  const reply = (text: string, href: string, action: string, followups: string[]): ChatReply => ({ text, href, action, suggestions: followups });
  if (/\b(track|tracking|status|delivery|shipment)\b/.test(question))
    return reply('You can check your order on Track my order using your reference and verification details. I cannot access orders or tracking details in this conversation. Please enter those details only on the tracking page.', '/track-order', 'Track my order', ['Contact the team']);
  if (/\b(stock|availability|available)\b/.test(question))
    return reply('Check the current listing for availability. Out-of-stock products cannot be added to My Order. For a particular item, please contact the team; I cannot confirm live stock here.', '/products', 'Explore products', ['Contact the team']);
  if (/\b(my order|cart|basket)\b/.test(question) && !/\b(place|how|quote|quotation)\b/.test(question))
    return reply('My Order holds the products you select while browsing. Open it to review your items and quantities. I cannot view or change your selection from this conversation.', '/cart', 'Open My Order', ['How do I place an order?', 'Track my order']);
  if (/\b(order|quotation|quote|pricing|price|request)\b/.test(question))
    return reply('Choose available products and add them to My Order, then review your selection and submit a quotation request there. A request does not reserve stock or confirm a purchase. I cannot confirm prices or place an order in this conversation.', '/cart', 'Open My Order', ['Explore products', 'Contact the team']);
  if (/\b(contact|phone|call|email|message|reach|team|human|agent)\b/.test(question))
    return reply(`You can reach the team through Contact. Our listed numbers are ${company.phone} and ${company.mobile}. This conversation does not send a message to the team.`, '/contact', 'Contact Iraseth', ['Explore products']);
  if (/\b(office|address|where|location|map)\b/.test(question))
    return reply(`Our listed office address is ${company.address}`, '/contact', 'View contact details', ['Contact the team']);
  if (/\b(company|about|iraseth|established)\b/.test(question))
    return reply(`Iraseth Pharma Incorporated provides medical and diagnostic devices, laboratory supplies and related healthcare products. The company was established in ${company.established}.`, '/about', 'About Iraseth', ['Explore products', 'Contact the team']);
  if (/\b(product|products|catalog|offer|equipment|supplies)\b/.test(question))
    return reply('Our catalog covers medical and diagnostic devices, laboratory supplies and related healthcare products. Explore the currently published listings for product details.', '/products', 'Explore products', ['How do I place an order?', 'Contact the team']);
  return reply('I don’t have a verified answer to that question. I can guide you to products, My Order or tracking. For anything else, please contact the team directly.', '/contact', 'Contact the team', ['Explore products', 'Track my order']);
}

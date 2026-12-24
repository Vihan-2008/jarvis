/** Opening another app with things filled in, on any phone. The address is always put together here, from plain fields: what the AI
 *  gives is never opened as an address. Nothing is sent or called by it; the last tap is the owner's. */
export type Way = { title: string; lines: string[]; button: string; url: string };
type Fields = Record<string, unknown>;

const words = (x: unknown, most = 2000) => String(x ?? '').replace(/[\u0000-\u0009\u000b-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/g, '').trim().slice(0, most);
/** Only a plain number: never one with * or #, which some networks take as a command. */
const number = (x: unknown) => { const n = words(x, 40).replace(/[\s().-]/g, ''); return /^\+?\d{3,15}$/.test(n) ? n : ''; };
const mail = (x: unknown) => { const a = words(x, 200); return /^[^\s@?&,;:<>"%]+@[^\s@?&,;:<>"%]+\.[^\s@?&,;:<>"%]+$/.test(a) ? a : ''; };
const q = encodeURIComponent;

export const KINDS = ['text_message', 'whatsapp', 'call', 'email', 'route', 'ride', 'music', 'video', 'web_search'] as const;

export function way(kind: unknown, f: Fields, ios: boolean): Way | null {
  const text = words(f.text), to = words(f.to, 200), n = number(f.to);
  if (kind === 'text_message') return text ? { title: n ? `Message to ${n}` : 'A message', lines: [text], button: 'Open Messages', url: `sms:${n}${ios ? '&' : '?'}body=${q(text)}` } : null;
  if (kind === 'whatsapp') return text ? { title: n ? `WhatsApp to ${n}` : 'A WhatsApp message', lines: [text], button: 'Open WhatsApp', url: `https://wa.me/${n.replace('+', '')}?text=${q(text)}` } : null;
  if (kind === 'call') return n ? { title: `Call ${n}`, lines: [], button: 'Open Phone', url: `tel:${n}` } : null;
  if (kind === 'email') {
    const subject = words(f.subject, 300), a = mail(f.to);
    return text || subject ? { title: a ? `Email to ${a}` : 'An email', lines: [subject, text].filter(Boolean), button: 'Open Mail', url: `mailto:${a}?subject=${q(subject)}&body=${q(text)}` } : null;
  }
  if (kind === 'route') return to ? { title: `The way to ${to}`, lines: [], button: 'Open Maps', url: ios ? `https://maps.apple.com/?daddr=${q(to)}` : `https://www.google.com/maps/dir/?api=1&destination=${q(to)}` } : null;
  if (kind === 'ride') return to ? { title: `A ride to ${to}`, lines: [], button: 'Open Uber', url: `https://m.uber.com/ul/?action=setPickup&pickup=my_location&dropoff[nickname]=${q(to)}&dropoff[formatted_address]=${q(to)}` } : null;
  if (!text) return null;
  if (kind === 'music') return { title: `“${text}” in Spotify`, lines: [], button: 'Open Spotify', url: `https://open.spotify.com/search/${q(text)}` };
  if (kind === 'video') return { title: `“${text}” on YouTube`, lines: [], button: 'Open YouTube', url: `https://www.youtube.com/results?search_query=${q(text)}` };
  if (kind === 'web_search') return { title: `Search for “${text}”`, lines: [], button: 'Search the web', url: `https://www.google.com/search?q=${q(text)}` };
  return null;
}

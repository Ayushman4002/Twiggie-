import { UtensilsCrossed, Sparkles } from 'lucide-react';

export function Brand({ light = false }) {
  return <div className={'brand ' + (light ? 'brand-light' : '')}>
    <span className="brand-mark"><UtensilsCrossed size={21} strokeWidth={2.4}/></span>
    <div><strong>twiggy<span>.</span></strong><small>GENIE</small></div>
  </div>;
}

export function GenieMark({ size = 22 }) {
  return <span className="genie-mark"><Sparkles size={size} strokeWidth={1.9}/></span>;
}

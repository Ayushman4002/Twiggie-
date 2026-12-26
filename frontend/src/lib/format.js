export const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
export const allergens = [
  ['peanut', 'Peanuts'], ['tree_nut', 'Tree nuts'], ['dairy', 'Dairy'],
  ['gluten', 'Gluten'], ['soy', 'Soy'], ['egg', 'Egg'], ['shellfish', 'Shellfish'],
];
export const diets = [['veg','Vegetarian'],['nonveg','Non-vegetarian'],['jain','Jain'],['eggetarian','Eggetarian']];
export const rupees = value => new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
}).format(Number(value) || 0);
export const dietName = value => diets.find(d => d[0] === value)?.[1] || value || 'Not set';
export const titleCase = value => String(value || '').replaceAll('_', ' ').toLowerCase().replace(/\b\w/g, x => x.toUpperCase());
export const emptyCart = () => ({ cart_id: null, version: 0, items: [], total_amount: 0 });
export const orderStages = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'];
export const makeId = () => globalThis.crypto?.randomUUID?.() || Date.now() + '-' + Math.random();

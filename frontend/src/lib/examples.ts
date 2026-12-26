import type { Slug } from "./subsplit";

// Snapshots of previews in a new sandbox room. Only Chat uses live card
// settings, remaining limits and inventory. All amounts are in paise.
export type Example = {
  label: string;
  icon: string;
  prompt: string;
  people: number;
  total: number;
  discounts: Record<Slug, number>;
};

export const examples: Example[] = [
  {
    label: "Dinner for 4",
    icon: "🍛",
    prompt: "Zomato ₹2,000 for all 4",
    people: 4,
    total: 200000,
    discounts: { you: 10000, bobby: 30000, priya: 20000, arjun: 10000 },
  },
  {
    label: "Movie night",
    icon: "🍿",
    prompt: "Book Dune for 3 members",
    people: 3,
    total: 105000,
    discounts: { you: 12600, bobby: 10500, priya: 35000, arjun: 5250 },
  },
  {
    label: "Airport cab",
    icon: "🚕",
    prompt: "Get an airport cab for all 4",
    people: 4,
    total: 119000,
    discounts: { you: 23800, bobby: 9520, priya: 11900, arjun: 12000 },
  },
  {
    label: "Party snacks",
    icon: "🛒",
    prompt: "Party snacks from Blinkit for all 4",
    people: 4,
    total: 49900,
    discounts: { you: 5988, bobby: 4990, priya: 7485, arjun: 9980 },
  },
];

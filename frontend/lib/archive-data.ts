import type { ArchiveArtKind } from "../components/archive-item-art";

export type ArchiveItem = {
  id: string;
  name: string;
  type: "LOST" | "FOUND";
  category: string;
  location: string;
  date: string;
  description: string;
  art: ArchiveArtKind;
  status: string;
};

// These are clearly labeled sample listings for the frontend preview. They are
// not records from the protected reporting API or real campus users.
export const archiveItems: ArchiveItem[] = [
  { id: "sample-01", name: "Black wireless headphones", type: "FOUND", category: "Electronics", location: "Central Library · Reading Hall", date: "2026-10-29", description: "Over-ear headphones with a soft padded band. Handed in at the library desk in this sample listing.", art: "headphones", status: "At the Office" },
  { id: "sample-02", name: "Blue university ID card", type: "FOUND", category: "ID & Cards", location: "Academic Block B · Ground floor", date: "2026-10-28", description: "Blue campus card found near the lecture rooms. The sample image uses a fictional card face.", art: "id", status: "At the Office" },
  { id: "sample-03", name: "Brown leather wallet", type: "LOST", category: "Personal items", location: "Student Centre · Food court", date: "2026-10-27", description: "Small brown leather wallet. The reporter remembers using it around lunchtime.", art: "wallet", status: "Looking for owner" },
  { id: "sample-04", name: "Mathematics notebook", type: "FOUND", category: "Books & stationery", location: "Lecture Hall 5 · Row 3", date: "2026-10-26", description: "Ruled notebook with handwritten calculus notes. No name is visible in this sample listing.", art: "notebook", status: "At the Office" },
  { id: "sample-05", name: "Silver water bottle", type: "LOST", category: "Drinkware", location: "Sports Complex · Court entrance", date: "2026-10-25", description: "Insulated steel bottle with a dark screw-top lid.", art: "bottle", status: "Looking for owner" },
  { id: "sample-06", name: "Black backpack", type: "FOUND", category: "Bags", location: "Cafeteria · Outdoor tables", date: "2026-10-24", description: "Medium backpack found beside the outdoor seating. It was turned in to the Office.", art: "backpack", status: "At the Office" },
];


import Image from "next/image";
import { CampusEngraving } from "./campus-engraving";

const campusPhoto = "https://www.bennett.edu.in/wp-content/uploads/2021/07/A-Block-Administrative-block.jpg";

export function CampusPhoto() {
  return (
    <div className="campus-photo" role="img" aria-label="Bennett University Administrative Block">
      <CampusEngraving />
      <Image fill sizes="(max-width: 760px) 100vw, 55vw" src={campusPhoto} alt="" aria-hidden="true" fetchPriority="high" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true; }} />
      <span className="campus-photo-caption">BENNETT UNIVERSITY · ADMINISTRATIVE BLOCK</span>
      <span className="campus-photo-tape" aria-hidden="true" />
    </div>
  );
}

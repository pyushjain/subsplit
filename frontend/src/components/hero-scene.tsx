import { useState, type ReactNode } from "react";
import { Pause, Play } from "lucide-react";
import "./hero-scene.css";

// The paths and pivots use the original 1774 × 887 illustration's coordinates.
// Referencing a single texture keeps the fur, lighting and faces consistent.
function Piece({
  id,
  outline,
  children,
}: {
  id: string;
  outline: string;
  children?: ReactNode;
}) {
  return (
    <>
      <clipPath id={id}>
        <path d={outline} />
      </clipPath>
      <g className={id}>
        <g clipPath={`url(#${id})`}>
          <use href="#plush-texture" />
          {children}
        </g>
      </g>
    </>
  );
}

// A little adjacent fur covers the open eyes during each blink.
function Blink({
  id,
  eyes,
  lids,
  offset,
  x = 0,
}: {
  id: string;
  eyes: string;
  lids: string;
  offset: number;
  x?: number;
}) {
  return (
    <g className="blink">
      <clipPath id={id}>
        <path d={eyes} />
      </clipPath>
      <g clipPath={`url(#${id})`}>
        <use href="#plush-texture" x={x} y={offset} />
      </g>
      <path
        d={lids}
        stroke="#27181a"
        strokeWidth="6"
        strokeLinecap="round"
        fill="none"
      />
    </g>
  );
}

export function HeroScene() {
  const [paused, pause] = useState(false);

  return (
    <>
      <div className={paused ? "scenery paused" : "scenery"} aria-hidden="true">
        <svg
          className="friends"
          focusable="false"
          viewBox="0 0 1774 887"
          preserveAspectRatio="none"
        >
          <defs>
            <image
              id="plush-texture"
              href="/hills.webp"
              width="1774"
              height="887"
            />
            <image
              id="sand-texture"
              href="/sky.webp"
              width="1774"
              height="887"
            />
            <radialGradient id="ground-shadow">
              <stop stopColor="#772704" stopOpacity=".68" />
              <stop offset="1" stopColor="#a44106" stopOpacity="0" />
            </radialGradient>
          </defs>
          <g className="left-friends">
            <ellipse
              cx="274"
              cy="795"
              rx="278"
              ry="37"
              transform="rotate(6 274 795)"
              fill="url(#ground-shadow)"
            />
            <Piece
              id="coin-high"
              outline="M287 215Q287 190 316 181C350 176 416 234 404 262Q391 297 357 286Q294 260 287 215Z"
            />
            <Piece
              id="coin-low"
              outline="M255 301L265 285C285 282 330 317 321 329L312 340C299 344 255 314 255 301Z"
            />
            <g className="coral">
              <clipPath id="back-fur">
                <path d="M42 450Q105 364 201 365Q219 387 206 419L97 501Q59 500 42 485Z" />
              </clipPath>
              <g clipPath="url(#back-fur)">
                <use
                  href="#plush-texture"
                  transform="translate(-170 -344) scale(3.8 2.2)"
                />
              </g>
              <Piece
                id="paw"
                outline="M181 338Q192 300 215 312Q241 330 209 375Z"
              />
              <Piece
                id="peek"
                outline="M0 341C40 257 140 238 192 337Q205 352 208 375Q101 390 66 499Q21 487 0 451Z"
              >
                <Blink
                  id="coral-eyes"
                  eyes="M109 333Q120 327 132 353Q134 372 117 363Q103 347 109 333ZM146 318Q158 312 168 338Q169 351 158 347Q146 336 146 318Z"
                  lids="M111 353q4 -9 13 -9 M151 336q2 -8 9 -8"
                  offset={18}
                  x={24}
                />
              </Piece>
            </g>
            <Piece
              id="sunny"
              outline="M66 532C91 382 254 314 347 481Q372 446 396 429L391 417L365 427C332 434 326 365 357 363L425 338C464 322 468 409 498 457C516 484 550 494 551 549L535 541L527 559L514 552L505 569L500 561L492 576L478 566L467 585Q461 532 431 505L401 563C452 677 427 747 357 812C315 825 100 780 34 779Q-9 697 36 626Q-26 544 66 532Z"
            >
              <Blink
                id="yellow-eyes"
                eyes="M220 483Q242 470 257 517Q260 545 233 528Q219 512 220 483ZM292 461Q311 452 322 495Q325 518 304 501Q291 483 292 461Z"
                lids="M226 513Q230 498 249 502 M298 488Q299 477 313 477"
                offset={-77}
                x={-10}
              />
            </Piece>
            <clipPath id="left-hill">
              <path d="M0 762 Q300 785 720 900 H0Z" />
            </clipPath>
            <g className="foreground" clipPath="url(#left-hill)">
              <use
                href="#sand-texture"
                transform="translate(0 -106) scale(1 1.12)"
              />
            </g>
          </g>
          <g className="right-friends">
            <ellipse
              cx="1560"
              cy="777"
              rx="236"
              ry="52"
              transform="rotate(-9 1560 777)"
              fill="url(#ground-shadow)"
            />
            <Piece
              id="coin-right"
              outline="M1604 386C1591 340 1668 259 1701 285L1720 300C1748 336 1664 432 1623 407Z"
            />
            <Piece
              id="coin-small"
              outline="M1276 559C1272 541 1324 479 1343 490L1354 499C1360 518 1311 576 1287 571Z"
            />
            <Piece
              id="sky-star"
              outline="M1324 382L1322 345Q1275 310 1309 288Q1326 276 1347 292L1371 276Q1419 192 1474 273L1486 301C1553 289 1564 343 1506 366L1493 412Q1523 464 1482 473Q1459 474 1433 439L1375 427Q1320 475 1289 413Q1281 384 1324 389Z"
            >
              <Blink
                id="blue-eyes"
                eyes="M1368 324Q1369 302 1382 300Q1395 301 1380 327Q1367 334 1368 324ZM1408 331Q1410 305 1425 305Q1437 313 1419 338Q1407 341 1408 331Z"
                lids="M1372 312q5 10 11 3 M1412 320q4 9 11 3"
                offset={18}
                x={-25}
              />
            </Piece>
            <Piece
              id="violet"
              outline="M1774 567C1738 460 1581 420 1477 531Q1443 496 1417 526Q1399 549 1422 605L1411 647C1360 594 1303 644 1335 714Q1358 772 1424 778Q1427 808 1450 818L1742 746L1774 698Z"
            >
              <Blink
                id="violet-eyes"
                eyes="M1519 550Q1533 516 1549 520Q1554 531 1535 553Q1516 569 1519 550ZM1581 575Q1586 538 1612 538Q1622 550 1598 578Q1581 587 1581 575Z"
                lids="M1524 536q14 -6 17 10 M1589 557q14 -7 18 9"
                offset={-70}
                x={32}
              />
            </Piece>
            <clipPath id="right-hill">
              <path d="M1070 900 Q1460 787 1774 726V900Z" />
            </clipPath>
            <g className="foreground" clipPath="url(#right-hill)">
              <use
                href="#sand-texture"
                transform="translate(1774 -363) scale(-1 1.41)"
              />
            </g>
          </g>
        </svg>
      </div>
      <button
        type="button"
        className="motion-toggle"
        aria-label={
          paused ? "Play character animations" : "Pause character animations"
        }
        onClick={() => pause(!paused)}
      >
        {paused ? (
          <Play size={14} fill="currentColor" />
        ) : (
          <Pause size={14} fill="currentColor" />
        )}
      </button>
    </>
  );
}

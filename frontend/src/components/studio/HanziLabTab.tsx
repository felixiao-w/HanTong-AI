"use client";

import { motion } from "framer-motion";
import { ChevronDown, HelpCircle, PenTool } from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  FormattedAiText,
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
  StudioSegmentedControl,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  analyzeHanziStudio,
  ApiError,
  type HanziAnalyzeRequest,
  type HanziAnalyzeResponse,
  type HanziCardItem,
  type HanziMode,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";

interface HanziLabTabProps {
  showPinyin: boolean;
  relayRequest: {
    chars: string;
    nonce: number;
    mode?: "inspect" | "compare";
  } | null;
  onRelayConsumed?: (nonce: number) => void;
  onUnauthorized: () => void;
}

const COMPARE_PRESETS = ["请清情", "大太犬", "人入", "已己巳", "未末"];

const RADICAL_PRESETS: { char: string; meaning: string }[] = [
  { char: "氵", meaning: "Air" },
  { char: "亻", meaning: "Orang" },
  { char: "口", meaning: "Mulut" },
  { char: "木", meaning: "Kayu" },
  { char: "心", meaning: "Hati" },
  { char: "火", meaning: "Api" },
];

const RADICAL_MEANING_MAP: Record<string, string> = {
  "氵": "air",
  "水": "air",
  "亻": "orang",
  "人": "orang",
  "口": "mulut",
  "木": "kayu",
  "心": "hati",
  "忄": "hati",
  "火": "api",
  "灬": "api",
  "手": "tangan",
  "扌": "tangan",
  "又": "tangan",
  "寸": "tangan/ukuran",
  "讠": "ucapan",
  "言": "ucapan",
  "女": "perempuan",
  "土": "tanah",
  "日": "matahari",
  "月": "bulan/tubuh",
  "目": "mata",
  "足": "kaki",
  "艹": "tumbuhan",
  "宀": "atap/rumah",
  "广": "atap/bangunan",
  "户": "pintu/rumah",
  "钅": "logam",
  "金": "logam",
  "饣": "makanan",
  "食": "makanan",
  "纟": "benang",
  "糸": "benang",
  "石": "batu",
  "雨": "hujan",
  "门": "pintu",
  "門": "pintu",
  "马": "kuda",
  "馬": "kuda",
  "鸟": "burung",
  "鳥": "burung",
  "鱼": "ikan",
  "魚": "ikan",
  "刂": "pisau",
  "刀": "pisau",
  "衤": "pakaian",
  "衣": "pakaian",
  "疒": "penyakit",
  "山": "gunung",
  "冫": "es",
  "风": "angin",
  "風": "angin",
  "舟": "perahu",
  "虫": "serangga",
  "犭": "hewan",
  "犬": "hewan",
  "王": "giok",
  "玉": "giok",
  "竹": "bambu",
  "米": "beras",
  "禾": "padi",
  "耳": "telinga",
  "页": "kepala",
  "頁": "kepala",
  "子": "anak",
  "贝": "harta",
  "貝": "harta",
  "田": "ladang",
  "阝": "tempat/bukit",
  "辶": "langkah/jalan",
  "彳": "langkah",
  "尸": "tubuh/tempat",
  "大": "besar",
  "小": "kecil",
  "力": "tenaga",
  "车": "kendaraan",
  "車": "kendaraan",
  "走": "berjalan",
  "见": "melihat",
  "見": "melihat",
  "示": "tanda/ibadah",
  "礻": "tanda/ibadah",
  "白": "putih",
  "巾": "kain",
  "弓": "busur",
  "戈": "senjata",
  "厂": "tebing",
  "牛": "sapi",
  "羊": "kambing",
};

const FORMATION_TYPE_OPTIONS = [
  { value: "", label: "Semua Cara Pembentukan" },
  { value: "pictophonetic", label: "Gabungan Arti + Bunyi" },
  { value: "ideographic", label: "Gabungan Arti" },
  { value: "pictographic", label: "Bentuk Gambar Asli" },
];

const FORMATION_LABEL_MAP: Record<string, string> = {
  pictophonetic: "Gabungan Arti + Bunyi",
  ideographic: "Gabungan Arti",
  pictographic: "Bentuk Gambar Asli",
};

const STRUCTURE_TYPE_OPTIONS = [
  { value: "", label: "Semua Susunan" },
  { value: "Kiri-Kanan", label: "Kiri & Kanan" },
  { value: "Atas-Bawah", label: "Atas & Bawah" },
  { value: "Keliling Kiri-Atas", label: "Atap & Sisi Kiri" },
  { value: "Keliling Kiri-Bawah", label: "Sisi Kiri & Bawah" },
  { value: "Keliling Kanan-Atas", label: "Atap & Sisi Kanan" },
  { value: "Keliling Atas", label: "Bingkai Atas & Samping" },
  { value: "Keliling Bawah", label: "Bingkai Bawah & Samping" },
  { value: "Keliling Kiri (Surround Left)", label: "Bingkai Kiri, Atas & Bawah" },
  { value: "Keliling Penuh", label: "Bingkai Penuh" },
  { value: "Kiri-Tengah-Kanan", label: "Tiga Kolom (Kiri-Tengah-Kanan)" },
  { value: "Atas-Tengah-Bawah", label: "Tiga Tingkat (Atas-Tengah-Bawah)" },
  { value: "Tumpuk", label: "Bertumpuk" },
  { value: "Atomik", label: "Satu Bentuk Utuh" },
];

const RESTORE_STRUCTURE_ALIASES: Record<string, string> = {
  "left-right": "Kiri-Kanan",
  left_right: "Kiri-Kanan",
  "left right": "Kiri-Kanan",
  "kiri-kanan": "Kiri-Kanan",
  "kiri kanan": "Kiri-Kanan",
  "top-bottom": "Atas-Bawah",
  top_bottom: "Atas-Bawah",
  "top bottom": "Atas-Bawah",
  "atas-bawah": "Atas-Bawah",
  "atas bawah": "Atas-Bawah",
  "upper-left": "Keliling Kiri-Atas",
  "keliling kiri-atas": "Keliling Kiri-Atas",
  "lower-left": "Keliling Kiri-Bawah",
  "keliling kiri-bawah": "Keliling Kiri-Bawah",
  "upper-right": "Keliling Kanan-Atas",
  "keliling kanan-atas": "Keliling Kanan-Atas",
  "surround above": "Keliling Atas",
  "keliling atas": "Keliling Atas",
  "surround below": "Keliling Bawah",
  "keliling bawah": "Keliling Bawah",
  "surround left": "Keliling Kiri (Surround Left)",
  "keliling kiri": "Keliling Kiri (Surround Left)",
  "keliling kiri (surround left)": "Keliling Kiri (Surround Left)",
  "full surround": "Keliling Penuh",
  "full-surround": "Keliling Penuh",
  "keliling penuh": "Keliling Penuh",
  "kiri-tengah-kanan": "Kiri-Tengah-Kanan",
  "atas-tengah-bawah": "Atas-Tengah-Bawah",
  overlaid: "Tumpuk",
  tumpuk: "Tumpuk",
  unbreakable: "Atomik",
  atomik: "Atomik",
  dasar: "Atomik",
};

const ORIGIN_HINT_ID_MAP: Record<string, string> = {
  heart: "hati",
  mind: "pikiran/hati",
  step: "langkah",
  walk: "berjalan",
  walking: "berjalan",
  movement: "gerakan",
  water: "air",
  liquid: "cairan",
  river: "sungai",
  hand: "tangan",
  person: "orang",
  man: "orang",
  human: "manusia",
  mouth: "mulut",
  wood: "kayu",
  tree: "pohon",
  fire: "api",
  earth: "tanah",
  soil: "tanah",
  eye: "mata",
  see: "melihat",
  sun: "matahari",
  day: "hari",
  sunlight: "cahaya matahari",
  moon: "bulan",
  night: "malam",
  speech: "ucapan",
  word: "kata/ucapan",
  words: "kata-kata",
  language: "bahasa",
  woman: "perempuan",
  female: "perempuan",
  roof: "atap",
  house: "rumah",
  building: "bangunan",
  shelter: "tempat berteduh",
  grass: "tumbuhan",
  plant: "tanaman",
  flower: "bunga",
  leaf: "daun",
  metal: "logam",
  gold: "emas/logam",
  food: "makanan",
  eat: "makan",
  silk: "benang sutra",
  thread: "benang",
  stone: "batu",
  rock: "batu",
  rain: "hujan",
  foot: "kaki",
  door: "pintu",
  gate: "gerbang",
  horse: "kuda",
  bird: "burung",
  fish: "ikan",
  knife: "pisau",
  blade: "bilah",
  clothes: "pakaian",
  cloth: "kain",
  garment: "pakaian",
  disease: "penyakit",
  illness: "penyakit",
  sickness: "sakit",
  mountain: "gunung",
  ice: "es",
  wind: "angin",
  boat: "perahu",
  ship: "kapal",
  insect: "serangga",
  bug: "serangga",
  animal: "hewan",
  dog: "hewan/anjing",
  jade: "giok",
  bamboo: "bambu",
  rice: "beras",
  grain: "padi/biji-bijian",
  flesh: "tubuh/daging",
  meat: "daging",
  bone: "tulang",
  ear: "telinga",
  head: "kepala",
  child: "anak",
  king: "raja",
  shell: "kerang/harta",
  money: "uang/harta",
  weapon: "senjata",
  axe: "kapak/senjata",
  field: "ladang",
  city: "kota/tempat",
  mound: "bukit",
  hill: "bukit",
  body: "tubuh",
  corpse: "tubuh",
  strength: "tenaga",
  power: "kekuatan",
  vehicle: "kendaraan",
  cart: "gerobak/kendaraan",
  white: "putih",
  big: "besar",
  large: "besar",
  small: "kecil",
  bow: "busur",
  cow: "sapi",
  ox: "sapi",
  sheep: "kambing",
  cover: "penutup/atap",
  sound: "suara",
  voice: "suara",
  time: "waktu",
  direction: "arah",
  hemp: "serat rami",
  bean: "kacang",
  beans: "kacang",
};

function normalizeRestoredStructureType(raw?: string | null): string {
  const cleaned = (raw || "").replace(/\s+/g, " ").trim();
  if (!cleaned || cleaned.toLowerCase() === "all") {
    return "";
  }
  const lower = cleaned.toLowerCase();
  if (RESTORE_STRUCTURE_ALIASES[lower]) {
    return RESTORE_STRUCTURE_ALIASES[lower];
  }
  const exactMatch = STRUCTURE_TYPE_OPTIONS.find(
    (opt) => opt.value && opt.value.toLowerCase() === lower
  );
  if (exactMatch) {
    return exactMatch.value;
  }
  const prefixMatch = STRUCTURE_TYPE_OPTIONS.find(
    (opt) => opt.value && lower.startsWith(opt.value.toLowerCase())
  );
  return prefixMatch ? prefixMatch.value : cleaned;
}

function getFriendlyStructureLabel(raw?: string): string {
  const normalized = normalizeRestoredStructureType(raw);
  if (!normalized) {
    return "Susunan Belum Tercatat";
  }
  const matched = STRUCTURE_TYPE_OPTIONS.find((opt) => opt.value === normalized);
  return matched ? matched.label : normalized;
}

function getFriendlyFormationLabel(raw?: string): string {
  const key = (raw || "").trim().toLowerCase();
  if (!key) {
    return "Bentuk Dasar";
  }
  return FORMATION_LABEL_MAP[key] ?? "Bentuk Dasar";
}

function getRadicalMeaning(rad?: string): string {
  const key = (rad || "").trim();
  return key ? RADICAL_MEANING_MAP[key] ?? "" : "";
}

function cleanDecompositionParts(raw?: string): string[] {
  if (!raw) {
    return [];
  }
  // Hapus seluruh simbol kontrol susunan Unicode (IDC U+2FF0–U+2FFF) & karakter rusak agar 0 kotak tofu
  const stripped = raw
    .replace(/[\u2FF0-\u2FFF]/g, " ")
    .replace(/[?？+＋/／,，;；:：()（）[\]【】\s]+/g, " ")
    .trim();
  if (!stripped) {
    return [];
  }
  return Array.from(stripped).filter((ch) => ch.trim().length > 0);
}

function formatFriendlyOriginHint(rawHint?: string): string {
  const cleaned = (rawHint || "").trim();
  if (!cleaned) {
    return "Belum ada catatan asal bentuk huruf.";
  }
  const lower = cleaned.toLowerCase();
  if (ORIGIN_HINT_ID_MAP[lower]) {
    return `Berkaitan dengan: ${ORIGIN_HINT_ID_MAP[lower]}`;
  }
  const tokens = lower
    .split(/[^a-z]+/)
    .filter((tok) => tok.length >= 2 && tok !== "to" && tok !== "of" && tok !== "the" && tok !== "and");
  const mapped: string[] = [];
  const seen = new Set<string>();
  for (const tok of tokens) {
    const idWord = ORIGIN_HINT_ID_MAP[tok];
    if (idWord && !seen.has(idWord)) {
      seen.add(idWord);
      mapped.push(idWord);
    }
    if (mapped.length >= 3) {
      break;
    }
  }
  if (mapped.length > 0) {
    return `Berkaitan dengan: ${mapped.join(", ")}`;
  }
  return `Petunjuk arti: ${cleaned}`;
}

function isNonStandardUnicodeBlock(block?: string): boolean {
  const norm = (block || "").trim().toLowerCase();
  return Boolean(norm) && norm !== "cjk unified ideographs";
}

function stripCharPrefix(entry: string | undefined, char: string): string {
  if (!entry) {
    return "";
  }
  const prefix = `${char}:`;
  if (entry.startsWith(prefix)) {
    return entry.slice(prefix.length).trim();
  }
  return entry.trim();
}

function getComplexityStyle(complexity: string): {
  dotClass: string;
  textClass: string;
} {
  const low = (complexity || "").toLowerCase();
  if (low.includes("mudah")) {
    return {
      dotClass: "bg-emerald-500",
      textClass: "text-[var(--ok-text)]",
    };
  }
  if (low.includes("sedang")) {
    return {
      dotClass: "bg-amber-500",
      textClass: "text-[var(--warn-text)]",
    };
  }
  return {
    dotClass: "bg-[var(--accent)]",
    textClass: "text-[var(--danger-text)]",
  };
}

function StructureDiagramSvg({ structureType }: { structureType?: string }) {
  const norm = normalizeRestoredStructureType(structureType);
  const accentFill = "rgba(var(--mod-rgb), 0.24)";
  const accentStroke = "rgb(var(--mod-rgb))";
  const innerFill = "rgba(148, 148, 156, 0.14)";
  const innerStroke = "var(--text-muted)";

  let content = (
    <rect
      x="4"
      y="4"
      width="20"
      height="20"
      rx="3"
      fill={accentFill}
      stroke={accentStroke}
      strokeWidth="1.75"
    />
  );

  switch (norm) {
    case "Kiri-Kanan":
      content = (
        <>
          <rect x="2" y="3" width="11" height="22" rx="2.5" fill={accentFill} stroke={accentStroke} strokeWidth="1.5" />
          <rect x="15" y="3" width="11" height="22" rx="2.5" fill={innerFill} stroke={innerStroke} strokeWidth="1.5" />
        </>
      );
      break;
    case "Atas-Bawah":
      content = (
        <>
          <rect x="3" y="2" width="22" height="11" rx="2.5" fill={accentFill} stroke={accentStroke} strokeWidth="1.5" />
          <rect x="3" y="15" width="22" height="11" rx="2.5" fill={innerFill} stroke={innerStroke} strokeWidth="1.5" />
        </>
      );
      break;
    case "Kiri-Tengah-Kanan":
      content = (
        <>
          <rect x="2" y="3" width="6.5" height="22" rx="2" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" />
          <rect x="10.75" y="3" width="6.5" height="22" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
          <rect x="19.5" y="3" width="6.5" height="22" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Atas-Tengah-Bawah":
      content = (
        <>
          <rect x="3" y="2" width="22" height="6.5" rx="2" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" />
          <rect x="3" y="10.75" width="22" height="6.5" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
          <rect x="3" y="19.5" width="22" height="6.5" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Kiri-Atas":
      content = (
        <>
          <path d="M3 25 V4 H25 V9.5 H8.5 V25 Z" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" strokeLinejoin="round" />
          <rect x="11" y="12" width="14" height="13" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Kiri-Bawah":
      content = (
        <>
          <path d="M3 3 V24 H25 V18.5 H8.5 V3 Z" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" strokeLinejoin="round" />
          <rect x="11" y="3" width="14" height="13" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Kanan-Atas":
      content = (
        <>
          <path d="M3 4 H25 V25 H19.5 V9.5 H3 Z" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" strokeLinejoin="round" />
          <rect x="3" y="12" width="14" height="13" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Atas":
      content = (
        <>
          <path d="M3 25 V4 H25 V25 H20 V9.5 H8 V25 Z" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" strokeLinejoin="round" />
          <rect x="10.5" y="12" width="7" height="13" rx="1.8" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Bawah":
      content = (
        <>
          <path d="M3 3 V24 H25 V3 H20 V18.5 H8 V3 Z" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" strokeLinejoin="round" />
          <rect x="10.5" y="3" width="7" height="13" rx="1.8" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Kiri (Surround Left)":
      content = (
        <>
          <path d="M25 3 H3 V25 H25 V20 H8.5 V8 H25 Z" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" strokeLinejoin="round" />
          <rect x="11" y="10.5" width="14" height="7" rx="1.8" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Keliling Penuh":
      content = (
        <>
          <rect x="2.5" y="2.5" width="23" height="23" rx="3" fill={accentFill} stroke={accentStroke} strokeWidth="1.6" />
          <rect x="7.5" y="7.5" width="13" height="13" rx="2" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
        </>
      );
      break;
    case "Tumpuk":
      content = (
        <>
          <rect x="3" y="3" width="15" height="15" rx="2.5" fill={innerFill} stroke={innerStroke} strokeWidth="1.4" />
          <rect x="10" y="10" width="15" height="15" rx="2.5" fill={accentFill} stroke={accentStroke} strokeWidth="1.4" />
        </>
      );
      break;
    default:
      break;
  }

  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 28 28"
      fill="none"
      aria-hidden="true"
      className="h-7 w-7 shrink-0"
    >
      {content}
    </svg>
  );
}

interface BeginnerInfoTipProps {
  id: string;
  label: string;
  description: string;
  activeTipId: string | null;
  onToggle: (id: string) => void;
}

function BeginnerInfoTip({
  id,
  label,
  description,
  activeTipId,
  onToggle,
}: BeginnerInfoTipProps) {
  const isOpen = activeTipId === id;
  return (
    <span className="relative inline-flex items-center">
      <button
        type="button"
        data-beginner-tip="true"
        aria-label={`Info tentang ${label}`}
        aria-expanded={isOpen}
        title={description}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          onToggle(id);
        }}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
      >
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {isOpen && (
        <span
          role="tooltip"
          data-beginner-tip="true"
          className="absolute bottom-full left-0 z-40 mb-2 w-60 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-normal normal-case leading-relaxed tracking-normal text-[var(--text-primary)] shadow-lg"
        >
          {description}
        </span>
      )}
    </span>
  );
}

export function HanziLabTab({
  showPinyin,
  relayRequest,
  onRelayConsumed,
  onUnauthorized,
}: HanziLabTabProps) {
  const [subMode, setSubMode] = useState<HanziMode>("inspect");
  const [characters, setCharacters] = useState<string>("麻婆豆腐");
  const [compareChars, setCompareChars] = useState<string>("大太犬");
  const [radical, setRadical] = useState<string>("氵");
  const [minStrokes, setMinStrokes] = useState<string>("");
  const [maxStrokes, setMaxStrokes] = useState<string>("8");
  const [etymologyType, setEtymologyType] = useState<string>("");
  const [structureType, setStructureType] = useState<string>("");

  const [showBeginnerGuide, setShowBeginnerGuide] = useState<boolean>(false);
  const [activeTipId, setActiveTipId] = useState<string | null>(null);

  const [result, setResult] = useState<HanziAnalyzeResponse | null>(null);
  const [historyRefreshKey, setHistoryRefreshKey] = useState<number>(0);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [justSucceeded, setJustSucceeded] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const lastHandledNonceRef = useRef<number>(0);
  const successTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!activeTipId) {
      return;
    }
    function handleCloseTip(e: MouseEvent) {
      const target = e.target as HTMLElement | null;
      if (!target || !target.closest("[data-beginner-tip='true']")) {
        setActiveTipId(null);
      }
    }
    function handleEscapeTip(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setActiveTipId(null);
      }
    }
    document.addEventListener("mousedown", handleCloseTip);
    window.addEventListener("keydown", handleEscapeTip);
    return () => {
      document.removeEventListener("mousedown", handleCloseTip);
      window.removeEventListener("keydown", handleEscapeTip);
    };
  }, [activeTipId]);

  const handleToggleTip = useCallback((id: string) => {
    setActiveTipId((prev) => (prev === id ? null : id));
  }, []);

  const minValNum = minStrokes.trim() ? Number(minStrokes) : NaN;
  const maxValNum = maxStrokes.trim() ? Number(maxStrokes) : NaN;
  const isStrokeRangeInverted =
    Number.isFinite(minValNum) &&
    Number.isFinite(maxValNum) &&
    minValNum > maxValNum;

  const runAnalysis = useCallback(
    async (override?: {
      mode?: HanziMode;
      chars?: string;
      rad?: string;
      structure?: string;
    }) => {
      const targetMode = override?.mode ?? subMode;
      const effectiveStructure =
        targetMode === "filter"
          ? (override?.structure ?? structureType).trim()
          : "";

      let resolvedMin: number | null =
        targetMode === "filter" && minStrokes.trim()
          ? Number(minStrokes)
          : null;
      let resolvedMax: number | null =
        targetMode === "filter" && maxStrokes.trim()
          ? Number(maxStrokes)
          : null;

      if (resolvedMin !== null && (!Number.isFinite(resolvedMin) || resolvedMin < 1)) {
        resolvedMin = null;
      }
      if (resolvedMax !== null && (!Number.isFinite(resolvedMax) || resolvedMax < 1)) {
        resolvedMax = null;
      }
      if (
        targetMode === "filter" &&
        resolvedMin !== null &&
        resolvedMax !== null &&
        resolvedMin > resolvedMax
      ) {
        const low = Math.min(resolvedMin, resolvedMax);
        const high = Math.max(resolvedMin, resolvedMax);
        resolvedMin = low;
        resolvedMax = high;
        setMinStrokes(String(low));
        setMaxStrokes(String(high));
      }

      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
        successTimerRef.current = null;
      }
      setJustSucceeded(false);
      setErrorMsg("");
      setIsLoading(true);
      try {
        const res = await analyzeHanziStudio({
          mode: targetMode,
          characters:
            targetMode === "inspect"
              ? override?.chars ?? characters
              : targetMode === "compare"
              ? override?.chars ?? compareChars
              : null,
          radical:
            targetMode === "filter" ? (override?.rad ?? radical) || null : null,
          min_strokes: resolvedMin,
          max_strokes: resolvedMax,
          etymology_type:
            targetMode === "filter" && etymologyType ? etymologyType : null,
          structure_type:
            targetMode === "filter" &&
            effectiveStructure &&
            effectiveStructure.toLowerCase() !== "all"
              ? effectiveStructure
              : undefined,
          limit: 12,
          show_pinyin: showPinyin,
        });
        setResult(res);
        setHistoryRefreshKey((k) => k + 1);
        setJustSucceeded(true);
        successTimerRef.current = window.setTimeout(() => {
          setJustSucceeded(false);
          successTimerRef.current = null;
        }, 1200);
      } catch (err) {
        setJustSucceeded(false);
        if (err instanceof ApiError) {
          if (err.status === 401) {
            onUnauthorized();
            return;
          }
          setErrorMsg(err.message);
        } else {
          setErrorMsg("Gagal menganalisis karakter Hanzi.");
        }
      } finally {
        setIsLoading(false);
      }
    },
    [
      subMode,
      showPinyin,
      characters,
      compareChars,
      radical,
      minStrokes,
      maxStrokes,
      etymologyType,
      structureType,
      onUnauthorized,
    ]
  );

  // Estafet Lintas-Modul: eksekusi tepat 1x per nonce baru & bersihkan setelah dikonsumsi
  useEffect(() => {
    if (!relayRequest || !relayRequest.chars) {
      return;
    }
    if (lastHandledNonceRef.current === relayRequest.nonce) {
      return;
    }
    lastHandledNonceRef.current = relayRequest.nonce;
    const targetMode: HanziMode =
      relayRequest.mode === "compare" ? "compare" : "inspect";
    setSubMode(targetMode);
    if (targetMode === "compare") {
      setCompareChars(relayRequest.chars);
    } else {
      setCharacters(relayRequest.chars);
    }
    onRelayConsumed?.(relayRequest.nonce);
    void runAnalysis({ mode: targetMode, chars: relayRequest.chars });
  }, [relayRequest, runAnalysis, onRelayConsumed]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runAnalysis();
  }

  function handleRestoreHistory(
    detail: StudioModuleHistoryDetail<HanziAnalyzeRequest, HanziAnalyzeResponse>
  ) {
    const req = detail.request || {};
    const restoredMode: HanziMode =
      req.mode === "compare" || req.mode === "filter" ? req.mode : "inspect";
    setSubMode(restoredMode);
    if (restoredMode === "compare") {
      setCompareChars(req.characters ?? "");
    } else if (restoredMode === "inspect") {
      setCharacters(req.characters ?? "");
    } else {
      setRadical(req.radical ?? "");
      let minR = req.min_strokes != null ? Number(req.min_strokes) : null;
      let maxR = req.max_strokes != null ? Number(req.max_strokes) : null;
      if (
        minR !== null &&
        maxR !== null &&
        Number.isFinite(minR) &&
        Number.isFinite(maxR) &&
        minR > maxR
      ) {
        const low = Math.min(minR, maxR);
        const high = Math.max(minR, maxR);
        minR = low;
        maxR = high;
      }
      setMinStrokes(minR != null && Number.isFinite(minR) ? String(minR) : "");
      setMaxStrokes(maxR != null && Number.isFinite(maxR) ? String(maxR) : "");
      setEtymologyType(req.etymology_type ?? "");
      setStructureType(normalizeRestoredStructureType(req.structure_type));
    }
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  return (
    <div className="space-y-6">
      {/* Panel Kontrol & Mode */}
      <div className="hsk-glass-liquid p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="relative z-10 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <StudioSegmentedControl
              ariaLabel="Mode Analisis Hanzi"
              layoutId="hanzi-submode-pill"
              value={subMode}
              onChange={(nextMode) => {
                setSubMode(nextMode);
                setActiveTipId(null);
              }}
              options={[
                { value: "inspect", label: "Bedah" },
                { value: "compare", label: "Bandingkan" },
                { value: "filter", label: "Filter" },
              ]}
            />

            <button
              type="button"
              aria-expanded={showBeginnerGuide}
              onClick={() => setShowBeginnerGuide((prev) => !prev)}
              className="hsk-clear-tile inline-flex h-9 items-center gap-1.5 rounded-xl px-3.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
            >
              <span>Baru belajar Hanzi? Panduan singkat</span>
              <ChevronDown
                aria-hidden="true"
                className={`h-3.5 w-3.5 transition-transform duration-200 ${
                  showBeginnerGuide ? "rotate-180" : "rotate-0"
                }`}
              />
            </button>
          </div>

          {showBeginnerGuide && (
            <div className="hsk-clear-tile grid gap-3 rounded-2xl p-4 text-xs leading-relaxed text-[var(--text-secondary)] sm:grid-cols-3">
              <div>
                <p className="font-semibold text-[var(--text-primary)]">
                  1. Bagian Kunci (Radikal)
                </p>
                <p className="mt-1">
                  Potongan utama huruf yang sering memberi petunjuk arti (mis.{" "}
                  <span className="font-hanzi-body font-semibold text-[var(--text-primary)]">
                    氵
                  </span>{" "}
                  menandakan air).
                </p>
              </div>
              <div>
                <p className="font-semibold text-[var(--text-primary)]">
                  2. Susunan Bagian Huruf
                </p>
                <p className="mt-1">
                  Bentuk penataan potongan penyusun huruf: kiri-kanan,
                  atas-bawah, atau membingkai.
                </p>
              </div>
              <div>
                <p className="font-semibold text-[var(--text-primary)]">
                  3. Urutan Goresan
                </p>
                <p className="mt-1">
                  Langkah menarik garis dari awal sampai akhir agar bentuk huruf
                  rapi dan proporsional.
                </p>
              </div>
            </div>
          )}

          {/* Hero Search Bar (Bedah & Bandingkan) */}
          {subMode !== "filter" ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2.5">
                <div className="studio-search-shell hsk-clear-select h-11 flex-1 px-3.5">
                  <input
                    type="text"
                    value={subMode === "inspect" ? characters : compareChars}
                    onChange={(e) =>
                      subMode === "inspect"
                        ? setCharacters(e.target.value)
                        : setCompareChars(e.target.value)
                    }
                    placeholder={
                      subMode === "inspect"
                        ? "Ketik satu atau beberapa karakter Hanzi, misal: 麻婆豆腐"
                        : "Masukkan 2–4 karakter mirip untuk dibandingkan, misal: 请清情"
                    }
                    className="font-hanzi-body h-full w-full bg-transparent text-base text-[var(--text-primary)] outline-none placeholder:font-sans placeholder:text-sm placeholder:text-[var(--text-muted)]"
                  />
                </div>
                <StatefulActionButton
                  type="submit"
                  variant="primary"
                  size="lg"
                  isLoading={isLoading}
                  isSuccess={justSucceeded}
                  loadingText="Membedah..."
                  successText="Selesai"
                  icon={<PenTool className="h-4 w-4" />}
                  className="shrink-0"
                >
                  Analisis
                </StatefulActionButton>
              </div>

              {subMode === "compare" && (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium text-[var(--text-muted)]">
                    Coba bandingkan:
                  </span>
                  {COMPARE_PRESETS.map((preset) => {
                    const active = compareChars === preset;
                    return (
                      <button
                        key={preset}
                        type="button"
                        data-selected={active ? "true" : undefined}
                        onClick={() => {
                          setCompareChars(preset);
                          void runAnalysis({ mode: "compare", chars: preset });
                        }}
                        style={
                          active ? { color: "rgb(var(--mod-rgb))" } : undefined
                        }
                        className="hsk-clear-tile font-hanzi-body inline-flex h-8 items-center rounded-lg px-2.5 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                      >
                        {preset}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          ) : (
            /* Baris Filter Ramah Pemula 2-Baris Sejajar Tinggi */
            <div className="space-y-4 border-t border-[var(--border-soft)] pt-4">
              <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-3">
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5">
                    <label
                      htmlFor="hanzi-radical-input"
                      className="studio-micro-label block"
                    >
                      Bagian Kunci (Radikal)
                    </label>
                    <BeginnerInfoTip
                      id="radical"
                      label="Bagian Kunci (Radikal)"
                      description="Potongan inti yang sering memberi petunjuk tema arti sebuah huruf Mandarin, seperti 氵 untuk air."
                      activeTipId={activeTipId}
                      onToggle={handleToggleTip}
                    />
                  </div>
                  <input
                    id="hanzi-radical-input"
                    type="text"
                    value={radical}
                    onChange={(e) => setRadical(e.target.value)}
                    placeholder="Contoh: 氵 atau 木"
                    className="studio-input hsk-clear-select font-hanzi-body h-11 px-3.5 text-base"
                  />
                </div>
                <div>
                  <label
                    htmlFor="hanzi-min-strokes-input"
                    className="studio-micro-label mb-1.5 block"
                  >
                    Min Goresan
                  </label>
                  <input
                    id="hanzi-min-strokes-input"
                    type="number"
                    min={1}
                    max={64}
                    value={minStrokes}
                    onChange={(e) => setMinStrokes(e.target.value)}
                    placeholder="1"
                    className="studio-input hsk-clear-select font-mono-nums h-11 px-3.5"
                  />
                </div>
                <div>
                  <label
                    htmlFor="hanzi-max-strokes-input"
                    className="studio-micro-label mb-1.5 block"
                  >
                    Max Goresan
                  </label>
                  <input
                    id="hanzi-max-strokes-input"
                    type="number"
                    min={1}
                    max={64}
                    value={maxStrokes}
                    onChange={(e) => setMaxStrokes(e.target.value)}
                    placeholder="8"
                    className="studio-input hsk-clear-select font-mono-nums h-11 px-3.5"
                  />
                </div>
              </div>

              {isStrokeRangeInverted && (
                <p
                  role="status"
                  className="rounded-xl border border-[var(--warn-border)] bg-[var(--warn-bg)] px-3.5 py-2 text-xs font-medium text-[var(--warn-text)]"
                >
                  Jumlah minimal tidak boleh lebih besar dari maksimal —
                  otomatis disesuaikan saat diterapkan.
                </p>
              )}

              <div className="grid grid-cols-1 items-end gap-3.5 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto]">
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5">
                    <label
                      htmlFor="hanzi-formation-select"
                      className="studio-micro-label block"
                    >
                      Cara Huruf Dibentuk
                    </label>
                    <BeginnerInfoTip
                      id="formation"
                      label="Cara Huruf Dibentuk"
                      description="Asal-usul bagaimana huruf tercipta: dari gambar benda, gabungan arti, atau gabungan arti dan bunyi."
                      activeTipId={activeTipId}
                      onToggle={handleToggleTip}
                    />
                  </div>
                  <select
                    id="hanzi-formation-select"
                    value={etymologyType}
                    onChange={(e) => setEtymologyType(e.target.value)}
                    className="studio-select hsk-clear-select h-11 w-full"
                  >
                    {FORMATION_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <div className="mb-1.5 flex items-center gap-1.5">
                    <label
                      htmlFor="hanzi-structure-select"
                      className="studio-micro-label block"
                    >
                      Bentuk Susunan
                    </label>
                    <BeginnerInfoTip
                      id="structure"
                      label="Bentuk Susunan"
                      description="Pola letak potongan huruf di dalam kotak, misalnya berdampingan kiri-kanan atau bertumpuk atas-bawah."
                      activeTipId={activeTipId}
                      onToggle={handleToggleTip}
                    />
                  </div>
                  <select
                    id="hanzi-structure-select"
                    value={structureType}
                    onChange={(e) => setStructureType(e.target.value)}
                    className="studio-select hsk-clear-select h-11 w-full"
                  >
                    {STRUCTURE_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value || "all"} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <StatefulActionButton
                  type="submit"
                  variant="primary"
                  size="lg"
                  isLoading={isLoading}
                  isSuccess={justSucceeded}
                  loadingText="Membedah..."
                  successText="Selesai"
                  className="w-full sm:col-span-2 lg:col-span-1 lg:min-w-[152px]"
                >
                  Terapkan
                </StatefulActionButton>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-[var(--text-muted)]">
                  Bagian kunci populer:
                </span>
                {RADICAL_PRESETS.map((preset) => {
                  const active = radical.trim() === preset.char;
                  return (
                    <button
                      key={preset.char}
                      type="button"
                      data-selected={active ? "true" : undefined}
                      onClick={() => setRadical(preset.char)}
                      style={
                        active ? { color: "rgb(var(--mod-rgb))" } : undefined
                      }
                      className="hsk-clear-tile inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                    >
                      <span className="font-hanzi-body text-sm">
                        {preset.char}
                      </span>
                      <span className="font-medium text-[var(--text-secondary)]">
                        {preset.meaning}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </form>
      </div>

      <StudioHistoryBar<HanziAnalyzeRequest, HanziAnalyzeResponse>
        module="hanzi"
        refreshKey={historyRefreshKey}
        onSelect={handleRestoreHistory}
        onUnauthorized={onUnauthorized}
      />

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard title="Membedah bagian kunci, susunan huruf, dan urutan goresan..." />
      )}

      {/* Hasil Analisis */}
      {result && (
        <motion.div
          variants={resultContainerVariants}
          initial="hidden"
          animate="visible"
          className={`space-y-6 transition-opacity duration-200 ${
            isLoading ? "pointer-events-none opacity-60" : "opacity-100"
          }`}
        >
          {result.ai_summary && (
            <motion.div variants={resultUnfoldVariants}>
              <div className="hsk-glass-liquid hsk-glass-liquid-accent p-6">
                <div className="relative z-10">
                  <h3 className="text-base font-semibold text-[var(--text-primary)]">
                    Ringkasan Karakter
                  </h3>
                  <FormattedAiText
                    text={result.ai_summary}
                    className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]"
                  />
                </div>
              </div>
            </motion.div>
          )}

          {/* Tabel Pembeda Karakter (Mode Compare) */}
          {result.mode === "compare" &&
            result.comparison_matrix &&
            (() => {
              const matrix = result.comparison_matrix;
              const itemByChar = new Map<string, HanziCardItem>(
                result.items.map((it) => [it.character, it])
              );
              const showComponentDiffRow = Boolean(
                (matrix.component_diff && matrix.component_diff.length > 0) ||
                  result.items.some(
                    (it) =>
                      Boolean(it.semantic_component) ||
                      Boolean(it.phonetic_component)
                  )
              );

              return (
                <motion.div
                  variants={resultUnfoldVariants}
                  className="space-y-4"
                >
                  <div className="hsk-glass-liquid p-6 lg:p-7">
                    <div className="relative z-10 space-y-5">
                      <div className="border-b border-[var(--border-soft)] pb-4">
                        <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                          Perbandingan Karakter:{" "}
                          <span
                            style={{ color: "rgb(var(--mod-rgb))" }}
                            className="font-hanzi-display text-xl"
                          >
                            {matrix.characters.join(" · ")}
                          </span>
                        </h3>
                      </div>

                      <div className="hsk-clear-tile overflow-x-auto rounded-2xl">
                        <table className="w-full min-w-[560px] border-collapse text-left text-sm">
                          <thead>
                            <tr className="border-b border-[var(--border-soft)]">
                              <th className="studio-micro-label px-4 py-3.5 align-middle">
                                Pembeda Karakter
                              </th>
                              {matrix.characters.map((char, idx) => {
                                const item =
                                  itemByChar.get(char) ?? result.items[idx];
                                const displayPinyin = showPinyin
                                  ? item?.pinyin_raw || item?.pinyin || ""
                                  : "";
                                return (
                                  <th
                                    key={char}
                                    className="px-4 py-3.5 align-top"
                                  >
                                    <div className="flex flex-wrap items-baseline gap-2">
                                      <span className="font-hanzi-display text-2xl font-bold leading-none text-[var(--text-primary)]">
                                        {char}
                                      </span>
                                      {displayPinyin && (
                                        <span
                                          style={{
                                            color: "rgb(var(--mod-rgb))",
                                          }}
                                          className="font-mono-nums text-xs font-semibold"
                                        >
                                          {displayPinyin}
                                        </span>
                                      )}
                                      {item?.is_polyphonic === true && (
                                        <span
                                          style={{
                                            borderColor:
                                              "rgba(var(--mod-rgb), 0.35)",
                                            backgroundColor:
                                              "rgba(var(--mod-rgb), 0.12)",
                                            color: "rgb(var(--mod-rgb))",
                                          }}
                                          className="inline-flex items-center rounded-md border px-1.5 py-0.5 text-[10px] font-semibold"
                                        >
                                          Multi-Bacaan
                                        </span>
                                      )}
                                    </div>
                                  </th>
                                );
                              })}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--border-soft)]">
                            <tr>
                              <th
                                scope="row"
                                className="px-4 py-3 text-xs font-semibold text-[var(--text-muted)]"
                              >
                                Bagian Kunci (Radikal)
                              </th>
                              {matrix.characters.map((char, idx) => {
                                const item =
                                  itemByChar.get(char) ?? result.items[idx];
                                const fallback = stripCharPrefix(
                                  matrix.radical_diff[idx],
                                  char
                                );
                                const radChar = item?.radical || fallback || "-";
                                const radMeaning = getRadicalMeaning(radChar);
                                return (
                                  <td
                                    key={char}
                                    className="px-4 py-3 font-semibold text-[var(--text-primary)]"
                                  >
                                    <span className="font-hanzi-body">
                                      {radChar}
                                    </span>
                                    {radMeaning && (
                                      <span className="ml-1.5 text-xs font-normal text-[var(--text-secondary)]">
                                        ({radMeaning})
                                      </span>
                                    )}
                                  </td>
                                );
                              })}
                            </tr>

                            <tr>
                              <th
                                scope="row"
                                className="px-4 py-3 text-xs font-semibold text-[var(--text-muted)]"
                              >
                                Jumlah Goresan
                              </th>
                              {matrix.characters.map((char, idx) => {
                                const item =
                                  itemByChar.get(char) ?? result.items[idx];
                                const fallback = stripCharPrefix(
                                  matrix.stroke_count_diff[idx],
                                  char
                                );
                                return (
                                  <td
                                    key={char}
                                    className="px-4 py-3 text-[var(--text-primary)]"
                                  >
                                    <span
                                      title={
                                        (item?.turning_stroke_count ?? 0) > 0
                                          ? `Termasuk ${item?.turning_stroke_count} goresan berbelok`
                                          : undefined
                                      }
                                      className="font-mono-nums tabular-nums font-semibold"
                                    >
                                      {item
                                        ? `${item.stroke_count} goresan`
                                        : fallback || "-"}
                                    </span>
                                  </td>
                                );
                              })}
                            </tr>

                            <tr>
                              <th
                                scope="row"
                                className="px-4 py-3 text-xs font-semibold text-[var(--text-muted)]"
                              >
                                Susunan Bagian Huruf
                              </th>
                              {matrix.characters.map((char, idx) => {
                                const item =
                                  itemByChar.get(char) ?? result.items[idx];
                                const fallback = stripCharPrefix(
                                  matrix.structure_ids_diff[idx],
                                  char
                                );
                                const parts = cleanDecompositionParts(
                                  item?.decomposition || fallback
                                );
                                const friendlyStructure =
                                  getFriendlyStructureLabel(item?.structure_type);
                                return (
                                  <td
                                    key={char}
                                    className="px-4 py-3 text-[var(--text-primary)]"
                                  >
                                    <div className="flex items-center gap-2.5">
                                      <StructureDiagramSvg
                                        structureType={item?.structure_type}
                                      />
                                      <div className="min-w-0">
                                        <span className="block text-xs font-semibold text-[var(--text-primary)]">
                                          {friendlyStructure}
                                        </span>
                                        {parts.length > 0 && (
                                          <span className="font-hanzi-body mt-0.5 block text-xs text-[var(--text-secondary)]">
                                            {parts.join(" + ")}
                                          </span>
                                        )}
                                      </div>
                                    </div>
                                  </td>
                                );
                              })}
                            </tr>

                            <tr>
                              <th
                                scope="row"
                                className="px-4 py-3 text-xs font-semibold text-[var(--text-muted)]"
                              >
                                Goresan Pertama
                              </th>
                              {matrix.characters.map((char, idx) => {
                                const item =
                                  itemByChar.get(char) ?? result.items[idx];
                                const fallback = stripCharPrefix(
                                  matrix.first_stroke_diff[idx],
                                  char
                                );
                                return (
                                  <td
                                    key={char}
                                    className="font-hanzi-body px-4 py-3 text-[var(--text-primary)]"
                                  >
                                    {item?.stroke_steps?.[0]?.stroke ||
                                      fallback ||
                                      "-"}
                                  </td>
                                );
                              })}
                            </tr>

                            {showComponentDiffRow && (
                              <tr
                                style={{
                                  backgroundColor:
                                    "rgba(var(--mod-rgb), 0.06)",
                                }}
                              >
                                <th
                                  scope="row"
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="px-4 py-3 text-xs font-semibold"
                                >
                                  Cara Mengingat Huruf
                                </th>
                                {matrix.characters.map((char, idx) => {
                                  const item =
                                    itemByChar.get(char) ?? result.items[idx];
                                  const hasStructured = Boolean(
                                    item?.semantic_component ||
                                      item?.phonetic_component
                                  );
                                  const fallback = stripCharPrefix(
                                    matrix.component_diff?.[idx],
                                    char
                                  );
                                  const semMeaning = getRadicalMeaning(
                                    item?.semantic_component
                                  );
                                  return (
                                    <td key={char} className="px-4 py-3">
                                      {hasStructured ? (
                                        <div className="space-y-0.5 text-xs">
                                          <p className="text-[var(--text-primary)]">
                                            <span className="text-[var(--text-muted)]">
                                              Petunjuk Arti:{" "}
                                            </span>
                                            <span className="font-hanzi-body font-semibold">
                                              {item?.semantic_component || "-"}
                                            </span>
                                            {semMeaning && (
                                              <span className="text-[var(--text-secondary)]">
                                                {" "}
                                                ({semMeaning})
                                              </span>
                                            )}
                                          </p>
                                          <p className="text-[var(--text-primary)]">
                                            <span className="text-[var(--text-muted)]">
                                              Petunjuk Bunyi:{" "}
                                            </span>
                                            <span className="font-hanzi-body font-semibold">
                                              {item?.phonetic_component || "-"}
                                            </span>
                                          </p>
                                        </div>
                                      ) : (
                                        <span className="font-hanzi-body text-xs text-[var(--text-primary)]">
                                          {fallback || "-"}
                                        </span>
                                      )}
                                    </td>
                                  );
                                })}
                              </tr>
                            )}

                            <tr>
                              <th
                                scope="row"
                                className="px-4 py-3 text-xs font-semibold text-[var(--text-muted)]"
                              >
                                Arti
                              </th>
                              {matrix.characters.map((char, idx) => {
                                const item =
                                  itemByChar.get(char) ?? result.items[idx];
                                return (
                                  <td
                                    key={char}
                                    className="px-4 py-3 text-xs leading-relaxed text-[var(--text-secondary)]"
                                  >
                                    {item?.definition || "-"}
                                  </td>
                                );
                              })}
                            </tr>
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>

                  <div className="hsk-glass-liquid hsk-glass-liquid-accent p-5 lg:p-6">
                    <div className="relative z-10">
                      <p
                        style={{ color: "rgb(var(--mod-rgb))" }}
                        className="text-sm font-semibold"
                      >
                        Tips Agar Tidak Tertukar
                      </p>
                      <FormattedAiText
                        text={matrix.ai_memory_tip}
                        className="mt-1.5 text-sm leading-relaxed text-[var(--text-primary)]"
                      />
                    </div>
                  </div>
                </motion.div>
              );
            })()}

          {/* Kartu Karakter 2 Kolom Lapang (Specimen Cards) */}
          {result.items.length === 0 ? (
            <StudioEmptyState message="Tidak ada karakter Hanzi yang cocok dengan kriteria tersebut." />
          ) : (
            <motion.div
              variants={resultContainerVariants}
              className="grid gap-5 md:grid-cols-2"
            >
              {result.items.map((card) => {
                const displayPinyin = showPinyin
                  ? card.pinyin_raw || card.pinyin
                  : "";
                const hasMemoryComponents = Boolean(
                  card.semantic_component || card.phonetic_component
                );
                const turningCount = card.turning_stroke_count ?? 0;
                const showUnicodeBadge = isNonStandardUnicodeBlock(
                  card.unicode_block
                );
                const radicalMeaning = getRadicalMeaning(card.radical);
                const semanticMeaning = getRadicalMeaning(
                  card.semantic_component
                );
                const cleanParts = cleanDecompositionParts(card.decomposition);
                const friendlyStructure = getFriendlyStructureLabel(
                  card.structure_type
                );
                const friendlyFormation = getFriendlyFormationLabel(
                  card.etymology_type
                );
                const friendlyOriginHint = formatFriendlyOriginHint(
                  card.etymology_hint
                );

                return (
                  <motion.div
                    key={card.character}
                    variants={resultUnfoldVariants}
                  >
                    <article
                      tabIndex={0}
                      className="hsk-glass-liquid flex h-full flex-col p-6 focus-visible:outline-none lg:p-7"
                    >
                      <div className="relative z-10 flex h-full flex-col">
                        <div className="flex items-start gap-5">
                          {/* Kotak Kaligrafi Mi Zi Ge */}
                          <div className="mizige-box hsk-clear-tile flex h-28 w-28 shrink-0 items-center justify-center rounded-2xl lg:h-32 lg:w-32">
                            <span className="font-hanzi-display text-6xl font-bold leading-none text-[var(--text-primary)] lg:text-7xl">
                              {card.character}
                            </span>
                          </div>

                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              {displayPinyin && (
                                <span
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="font-mono-nums text-base font-bold lg:text-lg"
                                >
                                  {displayPinyin}
                                </span>
                              )}
                              {card.stroke_complexity && (() => {
                                const compStyle = getComplexityStyle(
                                  card.stroke_complexity
                                );
                                return (
                                  <span
                                    className={`hsk-clear-tile inline-flex items-center gap-1.5 rounded-lg px-2.5 py-0.5 text-xs font-medium ${compStyle.textClass}`}
                                  >
                                    <span
                                      aria-hidden="true"
                                      className={`h-1.5 w-1.5 shrink-0 rounded-full ${compStyle.dotClass}`}
                                    />
                                    <span>{card.stroke_complexity}</span>
                                  </span>
                                );
                              })()}
                              {card.is_polyphonic === true && (
                                <span
                                  style={{
                                    borderColor: "rgba(var(--mod-rgb), 0.35)",
                                    backgroundColor:
                                      "rgba(var(--mod-rgb), 0.12)",
                                    color: "rgb(var(--mod-rgb))",
                                  }}
                                  className="inline-flex items-center rounded-lg border px-2 py-0.5 text-xs font-semibold"
                                >
                                  Multi-Bacaan (多音字)
                                </span>
                              )}
                              {showUnicodeBadge && card.unicode_block && (
                                <span className="inline-flex items-center rounded-lg border border-[var(--warn-border)] bg-[var(--warn-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--warn-text)]">
                                  Huruf Langka ({card.unicode_block})
                                </span>
                              )}
                            </div>

                            <p className="mt-2 text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                              {card.definition || "Definisi tidak tersedia"}
                            </p>

                            <div className="mt-2.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-sm text-[var(--text-secondary)]">
                              <span>
                                Bagian Kunci:{" "}
                                <strong className="font-hanzi-body text-base text-[var(--text-primary)]">
                                  {card.radical || "-"}
                                </strong>
                                {radicalMeaning && (
                                  <span className="ml-1 text-xs text-[var(--text-secondary)]">
                                    ({radicalMeaning})
                                  </span>
                                )}
                              </span>
                              <span>&bull;</span>
                              <span
                                title={
                                  turningCount > 0
                                    ? `Termasuk ${turningCount} goresan berbelok`
                                    : undefined
                                }
                              >
                                <strong className="font-mono-nums tabular-nums text-[var(--text-primary)]">
                                  {card.stroke_count}
                                </strong>{" "}
                                goresan
                              </span>
                            </div>
                          </div>
                        </div>

                        {/* Sub-blok Cara Mengingat Huruf */}
                        {hasMemoryComponents && (
                          <div className="hsk-clear-tile mt-4 rounded-2xl p-4 text-sm">
                            <p
                              style={{ color: "rgb(var(--mod-rgb))" }}
                              className="studio-micro-label"
                            >
                              Cara Mengingat Huruf
                            </p>
                            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs sm:text-sm">
                              {card.semantic_component && (
                                <span className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-soft)] px-2.5 py-1 text-[var(--text-primary)]">
                                  <span className="text-[var(--text-muted)]">
                                    Petunjuk Arti:
                                  </span>
                                  <strong className="font-hanzi-body font-semibold">
                                    {card.semantic_component}
                                  </strong>
                                  {semanticMeaning && (
                                    <span className="text-xs text-[var(--text-secondary)]">
                                      ({semanticMeaning})
                                    </span>
                                  )}
                                </span>
                              )}
                              {card.phonetic_component && (
                                <span className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-soft)] px-2.5 py-1 text-[var(--text-primary)]">
                                  <span className="text-[var(--text-muted)]">
                                    Petunjuk Bunyi:
                                  </span>
                                  <strong className="font-hanzi-body font-semibold">
                                    {card.phonetic_component}
                                  </strong>
                                </span>
                              )}
                            </div>
                            <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                              {card.semantic_component &&
                              card.phonetic_component
                                ? "Bagian arti memberi gambaran tema makna, sementara bagian bunyi membantu mengingat cara bacanya."
                                : card.semantic_component
                                ? "Gunakan bagian arti ini sebagai jangkar untuk mengingat makna huruf."
                                : "Gunakan bagian bunyi ini sebagai petunjuk untuk mengingat pelafalan huruf."}
                            </p>
                          </div>
                        )}

                        {/* Sub-blok Susunan Bagian Huruf & Cara Huruf Dibentuk */}
                        <div className="mt-4 grid gap-3 sm:grid-cols-2">
                          <div className="hsk-clear-tile rounded-2xl p-4 text-sm">
                            <p className="studio-micro-label">
                              Susunan Bagian Huruf
                            </p>
                            <div className="mt-2 flex items-start gap-3">
                              <StructureDiagramSvg
                                structureType={card.structure_type}
                              />
                              <div className="min-w-0">
                                <p className="text-sm font-semibold text-[var(--text-primary)]">
                                  {friendlyStructure}
                                </p>
                                {cleanParts.length > 0 ? (
                                  <div className="mt-1.5 flex flex-wrap items-center gap-1">
                                    {cleanParts.map((part, partIdx) => (
                                      <span
                                        key={`${card.character}-part-${partIdx}`}
                                        className="inline-flex items-center gap-1"
                                      >
                                        {partIdx > 0 && (
                                          <span className="text-xs text-[var(--text-muted)]">
                                            +
                                          </span>
                                        )}
                                        <span className="font-hanzi-body inline-flex h-6 min-w-[24px] items-center justify-center rounded-md border border-[var(--border-soft)] px-1.5 text-sm font-semibold text-[var(--text-primary)]">
                                          {part}
                                        </span>
                                      </span>
                                    ))}
                                  </div>
                                ) : (
                                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                                    Huruf tunggal utuh
                                  </p>
                                )}
                              </div>
                            </div>
                          </div>

                          <div className="hsk-clear-tile rounded-2xl p-4 text-sm">
                            <p className="studio-micro-label">
                              Cara Huruf Dibentuk
                            </p>
                            <p className="mt-2 text-sm font-semibold text-[var(--text-primary)]">
                              {friendlyFormation}
                            </p>
                            <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                              {friendlyOriginHint}
                            </p>
                          </div>
                        </div>

                        {/* Urutan Goresan Bernomor */}
                        <div className="mt-5 border-t border-[var(--border-soft)] pt-4">
                          <p className="studio-micro-label mb-2.5">
                            Urutan Goresan
                          </p>
                          {card.stroke_steps.length > 0 ? (
                            <div className="flex flex-wrap gap-2">
                              {card.stroke_steps.map((step) => (
                                <span
                                  key={`${card.character}-${step.step}`}
                                  className="hsk-clear-tile font-hanzi-body inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs text-[var(--text-primary)]"
                                >
                                  <span
                                    style={{ color: "rgb(var(--mod-rgb))" }}
                                    className="font-mono-nums font-bold"
                                  >
                                    {step.step}.
                                  </span>
                                  <span>{step.stroke}</span>
                                </span>
                              ))}
                            </div>
                          ) : (
                            <p className="text-sm text-[var(--text-muted)]">
                              {card.stroke_order_summary || "-"}
                            </p>
                          )}
                        </div>
                      </div>
                    </article>
                  </motion.div>
                );
              })}
            </motion.div>
          )}
        </motion.div>
      )}
    </div>
  );
}

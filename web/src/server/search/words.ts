import type { VehicleType } from "@/lib/types";

/** Everyday words for a vehicle, in English and in Roman Urdu with its loose spelling. */

/** What people mean by "gari": something with four wheels, not a motorcycle or a rickshaw. */
export const GARI_TYPES: VehicleType[] = ["car", "van", "pickup", "htv", "emergency"];

const TYPES: [RegExp, VehicleType][] = [
  [
    /\b(b[iy]kes?|baik|motor\s?(cycles?|bikes?|sa[iy]?[ck][aei]?ls?)|scoot(er|y)s?|two.?wheelers?|(honda|cg|cd|yb|ybr|gs|gd)[\s-]?(70|100|110|125|150))\b/i,
    "two_wheeler",
  ],
  [
    /\b(r[iae](ck|k|c|x)?sha+w?s?|r[iae](ck|k)s?h[ae]y|(q|ch)[iae]+n?[gqk]*\s?(q|ch|k)[iey]+|three.?wheelers?)\b/i,
    "three_wheeler",
  ],
  [/\b(vans?|hi\s?ace|(hi|high)\s?roof|wagon(?!\s?r\b))\b/i, "van"],
  [/\b(trucks?|trak|bus(es)?|tanker|dumper|trailer)\b/i, "htv"],
  [/\b(pick\s?ups?|shehzore|hilux)\b/i, "pickup"],
  [/\b(ambulance|police|fire)\b/i, "emergency"],
  [/\b(cars?|jeep|suv)\b/i, "car"],
];
const GARI = /\bga+(r+|d+)h?[iy]+(y?[aou]+n?)?\b/i;
const EVERY = /\b(sa+r[iaey]+|sa+b|tama+m|kul|ha+r|all|every)\b/i;

const COLOURS: [RegExp, string][] = [
  [/\b(red|la+l|surkh|maroon)\b/i, "red"],
  [/\b(white|s[aui]*f[aei]+d|chitt[iae])\b/i, "white"],
  [/\b(black|ka+l[iaey]|siya+h?)\b/i, "black"],
  [/\b(blue|n[ie]+l[iaey]|a+sma+ni)\b/i, "blue"],
  [/\b(yellow|p[ie]+l[iaey]|zard)\b/i, "yellow"],
  [/\b(green|ha+r[iaey]|sabz)\b/i, "green"],
  [/\b(gr[ea]y|silver|surmai|slaiti|cha+ndi)\b/i, "grey"],
  [/\b(brown|bh(u+|oo+)r[iaey])\b/i, "brown"],
  [/\b(orange|na+r[ai]ngi|malta)\b/i, "orange"],
  [/\b(golden|gold|sun[ea]h?ri)\b/i, "gold"],
];

const MAKES = /\b(suzuki|toyota|honda|daihatsu|mitsubishi|nissan|hyundai|yamaha)\b/i;
const MODELS: [RegExp, string][] = [
  [/\bmeh?ra+n\b/i, "Mehran"],
  [/\b[ck][ao]roll?a\b/i, "Corolla"],
  [/\bcivic\b/i, "Civic"],
  [/\balto\b/i, "Alto"],
  [/\b[ck]ultus\b/i, "Cultus"],
  [/\bswift\b/i, "Swift"],
  [/\bvitz\b/i, "Vitz"],
  [/\bbolan\b/i, "Bolan"],
  [/\b(honda|cg)[\s-]?125\b/i, "125"],
  [/\b(honda|cd)[\s-]?70\b/i, "70"],
];

export function makeIn(question: string): string | null {
  return question.match(MAKES)?.[0].toLowerCase() ?? null;
}

export function modelIn(question: string): string | null {
  return MODELS.find(([word]) => word.test(question))?.[1] ?? null;
}

/** True for the model name of a motorcycle, such as CG 125. */
export function isMotorcycle(model: string | null): boolean {
  return /^(cg|cd|cb|yb|ybr|gs|gd|gr|gsx?)[\s-]?\d{2,3}\b|pridor/i.test(model ?? "");
}

export function saysWrongWay(question: string): boolean {
  return /\b(ult[ia]|gh?ala+t|wrong)\s?(side|taraf|way|direction)\b/i.test(question);
}

/** What a question wants to see on the vehicle: "tooti hui gari", "sticker wali van". */
export function showsIn(question: string): "damage" | "decoration" | null {
  if (/\b(damaged?|dent(s|ed)?|scratch(es|ed)?|broken|toot[aiey]+|thuk[iey]+)\b/i.test(question)) {
    return "damage";
  }
  const added =
    /\b(stickers?|decorat(ed|ions?)|truck art|calligraphy|banner|likh[aiey]+|saj[aiey]+)\b/i;
  return added.test(question) ? "decoration" : null;
}

export function plateStatusIn(question: string): "read" | "unclear" | "missing" | null {
  if (!/\bplates?\b/i.test(question)) return null;
  if (/\b(without|no|bina|bagh?air|begh?air)\b/i.test(question)) return "missing";
  if (/\b(unclear|not clear)\b|clear nah?i/i.test(question)) return "unclear";
  return /\b(clear|readable|sa+f)\b/i.test(question) ? "read" : null;
}

/** True for a question about vehicles in general, such as "sab gariyan". */
export function namesVehicles(question: string): boolean {
  return GARI.test(question) || /\bvehicles?\b/i.test(question);
}

/** The types a question names. "Bus" beside "gari" is the Urdu word for "just". */
export function typesIn(question: string): VehicleType[] {
  const found = TYPES.filter(([word]) => word.test(question)).map(([, type]) => type);
  return GARI.test(question)
    ? found.filter((type) => type !== "htv" || /truck/i.test(question))
    : found;
}

/** True when a question says "gari" and names no other type. "All gariyan" are all vehicles. */
export function saysGari(question: string): boolean {
  if (!GARI.test(question) || typesIn(question).length > 0) return false;
  return colourIn(question) !== null || !EVERY.test(question);
}

/**
 * The same for a conversation: "aur safed?" after "laal gari" still means a car, so the last
 * question that says what kind of vehicle it is about decides.
 */
export function meansGari(questions: string[]): boolean {
  const last = questions.findLast((q) => namesVehicles(q) || typesIn(q).length > 0);
  return last !== undefined && saysGari(last);
}

/** The first colour, as one English word. */
export function colourIn(question: string): string | null {
  const at = COLOURS.flatMap(([word, name]) => {
    const found = question.match(word);
    return found ? [{ name, index: found.index ?? 0 }] : [];
  });
  return at.sort((a, b) => a.index - b.index)[0]?.name ?? null;
}

const NOT_PLATE =
  /^(cd|cg|yb|ybr|gs|gd|kal|aaj|raat|sham|din|se|to|tak|ke|ki|ka|ko|ye|wu|wo|aur|me|mein|wali|wala|last|top|at|in|on|of|the|from|and|or|for|jan|feb|mar|apr|may|jun|june|july|jul|aug|sep|sept|oct|nov|dec)$/i;

/** A number plate in a question: letters, then digits. "Kal 10 baje" is a time. */
export function plateIn(question: string): string | null {
  const plates = question.matchAll(
    /\b([a-z]{1,4})[\s-]?(\d{2,4})\b(?!\s?(:|baj|am\b|pm\b|min|gh?ant))/gi,
  );
  for (const [, letters, digits] of plates) {
    const word = NOT_PLATE.test(letters) || GARI.test(letters) || colourIn(letters);
    if (!word && typesIn(letters).length === 0) return letters + digits;
  }
  return null;
}

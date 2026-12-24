/**
 * Compares the model's answer with what the tools returned. The free model sometimes adds a vehicle
 * that no record has. An operator would act on it, so such an answer is never shown.
 */

const PLATE = /\b(?:[A-Z]{2}\d{2}\s?[A-Z]{3}|[A-Z]{1,4}[\s-]?\d{2,4})\b/g;
/** A number that counts vehicles: "2 white cars", "3 gariyan". Not the 15 of "7:15 am". */
const COUNT =
  /(?<![:.\d])(\d+)\s+(?!(?:am|pm|baj)\b)(?:[a-z]+\s+){0,2}?(?:vehicles?|cars?|vans?|(?:motor)?(?:bikes?|cycles?)|rickshaws?|trucks?|bus(?:es)?|records?|ga+[rd]+h?i\w*)\b/gi;
const WORDS: Record<string, number> = {
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
  eight: 8,
  nine: 9,
  ten: 10,
  teen: 3,
  char: 4,
  chaar: 4,
  paanch: 5,
  panch: 5,
  saat: 7,
  aath: 8,
};

const URDU =
  /\b(hai|hain|tha|thi|the[ey]n|mein|aur|nah?i|dikha\w*|batao|kitn[aeiy]\w*|kahan|kaun|kon\s?s[aiey]+|wal[iaey]|ga+[rd]+h?i\w*|kya|kab|mil[iaey]\w*|k[iao]|ko|se|laal|safe+d|ka+li|aa?j|kal|sab|ult[ia]|gh?ala?t|chori|guzr\w*)\b/gi;

const joined = (text: string) => text.toUpperCase().replace(/[^A-Z0-9]/g, "");

/** True for Roman Urdu. A short question such as "T 3855" goes on in the language before it. */
export function isUrdu(questions: string[]): boolean {
  const last = questions.findLast((q) => (q.match(/\b[a-z]{2,}\b/gi) ?? []).length > 1);
  return (last?.match(URDU) ?? []).length > 0;
}

/** Everything the tools said, so that an answer can be compared with it. */
export class Facts {
  private readonly texts: string[] = [];
  private readonly numbers = new Set<number>();
  private readonly counts = new Set<number>();

  /** Words that may be repeated: the conversation and the date of today. */
  allow(text: string) {
    this.texts.push(joined(text));
    for (const n of text.match(/\d+/g) ?? []) this.numbers.add(Number(n));
  }

  /** A number of vehicles, such as a total. */
  count(...numbers: number[]) {
    for (const n of numbers) this.counts.add(n);
  }

  /** The answer of a tool. Every whole number in it that is not part of a text is a count. */
  learn(value: unknown, name = "") {
    if (name === "id") return;
    if (typeof value === "string") this.allow(value);
    else if (typeof value === "number") {
      if (Number.isInteger(value)) this.count(value);
      else this.numbers.add(Math.round(value * 100));
    } else if (typeof value === "object" && value !== null) {
      for (const [key, inside] of Object.entries(value)) {
        if (!Array.isArray(value)) this.allow(key);
        this.learn(inside, key);
      }
    }
  }

  /** What an answer claims and no tool said. Empty for an answer that can be shown. */
  unknown(answer: string): string[] {
    const wrong: string[] = [];
    let rest = answer.replace(PLATE, (plate) => {
      if (this.texts.some((text) => text.includes(joined(plate)))) return " ";
      wrong.push(plate);
      return " ";
    });
    rest = rest.replace(/\b[a-z]+\b/gi, (word) => String(WORDS[word.toLowerCase()] ?? word));
    for (const [claim, n] of rest.matchAll(COUNT)) {
      if (!this.counts.has(Number(n))) wrong.push(claim);
    }
    for (const n of rest.match(/\d+/g) ?? []) {
      if (!this.numbers.has(Number(n)) && !this.counts.has(Number(n))) wrong.push(n);
    }
    return [...new Set(wrong)];
  }
}

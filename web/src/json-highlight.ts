export type JsonTokenKind = 'key' | 'string' | 'number' | 'literal' | 'punctuation' | 'plain';

export interface JsonToken {
  text: string;
  kind: JsonTokenKind;
}

// Strings stop at the end of the line so an unterminated string being typed only colors its own line.
const string = String.raw`"(?:[^"\\\n]|\\.)*"?`;
const pattern = new RegExp(
  `(${string})(?=\\s*:)|(${string})|(-?(?:0|[1-9]\\d*)(?:\\.\\d+)?(?:[eE][+-]?\\d+)?)|\\b(true|false|null)\\b|([{}[\\],:])`,
  'g',
);
const kinds: JsonTokenKind[] = ['key', 'string', 'number', 'literal', 'punctuation'];

// Split text into colored runs whose concatenation is exactly the input, including invalid JSON.
export function tokenizeJson(text: string): JsonToken[] {
  const tokens: JsonToken[] = [];
  let end = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > end) tokens.push({ text: text.slice(end, match.index), kind: 'plain' });
    tokens.push({ text: match[0], kind: kinds[match.slice(1).findIndex(group => group !== undefined)] });
    end = match.index + match[0].length;
  }
  if (end < text.length) tokens.push({ text: text.slice(end), kind: 'plain' });
  return tokens;
}

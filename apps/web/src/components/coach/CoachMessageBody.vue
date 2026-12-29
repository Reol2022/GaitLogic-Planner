<template>
  <div class="message-content">
    <template v-for="(block, index) in blocks" :key="index">
      <div v-if="block.kind === 'table'" class="table-scroll">
        <table class="gl-num">
          <thead>
            <tr>
              <th v-for="(cell, column) in block.head" :key="column" scope="col">
                <template v-for="(seg, si) in inlineSegments(cell)" :key="si">
                  <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
                  <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
                  <CoachTermText v-else :text="seg.text" :terms="terms" />
                </template>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, entry) in block.rows" :key="entry">
              <td v-for="(cell, column) in row" :key="column">
                <template v-for="(seg, si) in inlineSegments(cell)" :key="si">
                  <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
                  <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
                  <CoachTermText v-else :text="seg.text" :terms="terms" />
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <p v-else-if="block.kind === 'heading'" class="body-heading" :class="`heading-l${block.level}`">
        <template v-for="(seg, si) in inlineSegments(block.text)" :key="si">
          <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
          <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
          <CoachTermText v-else :text="seg.text" :terms="terms" />
        </template>
      </p>

      <ul v-else-if="block.kind === 'ul'" class="body-list">
        <li v-for="(item, li) in block.items" :key="li">
          <template v-for="(seg, si) in inlineSegments(item)" :key="si">
            <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
            <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
            <CoachTermText v-else :text="seg.text" :terms="terms" />
          </template>
        </li>
      </ul>

      <ol v-else-if="block.kind === 'ol'" class="body-list body-olist">
        <li v-for="(item, li) in block.items" :key="li">
          <template v-for="(seg, si) in inlineSegments(item)" :key="si">
            <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
            <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
            <CoachTermText v-else :text="seg.text" :terms="terms" />
          </template>
        </li>
      </ol>

      <blockquote v-else-if="block.kind === 'quote'" class="body-quote">
        <template v-for="(seg, si) in inlineSegments(block.text)" :key="si">
          <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
          <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
          <CoachTermText v-else :text="seg.text" :terms="terms" />
        </template>
      </blockquote>

      <pre v-else-if="block.kind === 'code'" class="body-code">{{ block.text }}</pre>

      <p v-else-if="block.kind === 'text'" class="body-paragraph">
        <template v-for="(seg, si) in inlineSegments(block.text)" :key="si">
          <strong v-if="seg.kind === 'bold'"><CoachTermText :text="seg.text" :terms="terms" /></strong>
          <code v-else-if="seg.kind === 'code'" class="inline-code">{{ seg.text }}</code>
          <CoachTermText v-else :text="seg.text" :terms="terms" />
        </template>
      </p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import CoachTermText from "./CoachTermText.vue";
import type { TermAnnotation } from "@gaitlogic/shared";

const props = defineProps<{ content: string; annotations?: TermAnnotation[] }>();
const terms = computed(() => props.annotations || []);

type Block =
  | { kind: "table"; head: string[]; rows: string[][] }
  | { kind: "heading"; level: number; text: string }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "quote" | "code" | "text"; text: string };

type InlineSegment = { kind: "text" | "bold" | "code"; text: string };

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((cell) => cell.trim());

const separator = (line: string) =>
  line.includes("|") && cells(line).every((cell) => /^:?-{3,}:?$/.test(cell));

/** Pure-text inline parser for **bold** and `code` (zero HTML interpretation). */
function inlineSegments(input: string): InlineSegment[] {
  const result: InlineSegment[] = [];
  const pattern = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g;
  let cursor = 0;
  for (const match of input.matchAll(pattern)) {
    const at = match.index ?? 0;
    if (at > cursor) result.push({ kind: "text", text: input.slice(cursor, at) });
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      result.push({ kind: "bold", text: token.slice(2, -2) });
    } else if (token.startsWith("`") && token.endsWith("`")) {
      result.push({ kind: "code", text: token.slice(1, -1) });
    } else {
      result.push({ kind: "text", text: token });
    }
    cursor = at + token.length;
  }
  if (cursor < input.length) result.push({ kind: "text", text: input.slice(cursor) });
  return result.length ? result : [{ kind: "text", text: input }];
}

const blocks = computed<Block[]>(() => {
  const lines = props.content.split(/\r?\n/);
  const result: Block[] = [];
  let text: string[] = [];

  const flush = () => {
    const joined = text.join("\n").trim();
    if (joined) result.push({ kind: "text", text: joined });
    text = [];
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line.trim()) {
      flush();
      continue;
    }
    if (/^\s*(?:`{3}|~{3})/.test(line)) {
      flush();
      const fence = line.trim().slice(0, 3);
      const code: string[] = [];
      while (i + 1 < lines.length) {
        const next = lines[++i];
        if (next.trim().startsWith(fence)) break;
        code.push(next);
      }
      result.push({ kind: "code", text: code.join("\n") });
    } else if (line.includes("|") && lines[i + 1] && separator(lines[i + 1])) {
      const head = cells(line);
      if (head.length < 2 || head.length > 12 || cells(lines[i + 1]).length !== head.length) {
        text.push(line);
        continue;
      }
      flush();
      i++;
      const rows: string[][] = [];
      while (lines[i + 1]?.includes("|") && rows.length < 80 && cells(lines[i + 1]).length === head.length) {
        rows.push(cells(lines[++i]));
      }
      result.push({ kind: "table", head, rows });
    } else if (/^(#{1,4})\s+/.test(line)) {
      flush();
      const m = line.match(/^(#{1,4})\s+(.*)$/);
      if (m) result.push({ kind: "heading", level: m[1].length, text: m[2].trim() });
    } else if (/^\s*[-*•]\s+/.test(line)) {
      flush();
      const items = [line.replace(/^\s*[-*•]\s+/, "").trim()];
      while (i + 1 < lines.length && /^\s*[-*•]\s+/.test(lines[i + 1])) {
        items.push(lines[++i].replace(/^\s*[-*•]\s+/, "").trim());
      }
      result.push({ kind: "ul", items });
    } else if (/^\s*\d+[.)]\s+/.test(line)) {
      flush();
      const items = [line.replace(/^\s*\d+[.)]\s+/, "").trim()];
      while (i + 1 < lines.length && /^\s*\d+[.)]\s+/.test(lines[i + 1])) {
        items.push(lines[++i].replace(/^\s*\d+[.)]\s+/, "").trim());
      }
      result.push({ kind: "ol", items });
    } else if (/^\s*>\s?/.test(line)) {
      flush();
      const quoteLines = [line.replace(/^\s*>\s?/, "")];
      while (i + 1 < lines.length && /^\s*>\s?/.test(lines[i + 1])) {
        quoteLines.push(lines[++i].replace(/^\s*>\s?/, ""));
      }
      result.push({ kind: "quote", text: quoteLines.join("\n").trim() });
    } else {
      text.push(line);
    }
  }
  flush();
  return result;
});
</script>

<style scoped>
.message-content {
  min-width: 0;
  max-width: 100%;
  overflow-wrap: anywhere;
  color: var(--ink);
  font-size: 14.5px;
  line-height: 1.78;
}

.body-paragraph {
  margin: 0 0 0.8em;
  white-space: pre-wrap;
}

.message-content > :last-child {
  margin-bottom: 0;
}

.body-heading {
  margin: 1.1em 0 0.52em;
  color: var(--ink);
  font-weight: 720;
  line-height: 1.38;
  letter-spacing: -0.015em;
}

.message-content > .body-heading:first-child {
  margin-top: 0;
}

.heading-l1,
.heading-l2 {
  font-size: 16.5px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--rule);
}

.heading-l3 {
  font-size: 15px;
  color: var(--a);
}

.heading-l4 {
  font-size: 14px;
  color: var(--mut);
}

.body-list {
  margin: 0.5em 0 0.85em;
  padding-left: 1.35em;
  display: grid;
  gap: 0.45em;
}

.body-list li {
  color: var(--ink);
}

.body-list li::marker {
  color: var(--vivid);
  font-weight: 700;
}

.body-quote {
  margin: 0.75em 0;
  padding: 10px 14px;
  border-left: 3px solid var(--vivid);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: var(--soft);
  color: var(--mut);
  font-size: 13.5px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.body-code {
  margin: 0.75em 0;
  padding: 12px 14px;
  overflow-x: auto;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--paper);
  color: var(--ink);
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.6;
}

.inline-code {
  padding: 1px 6px;
  border: 1px solid var(--rule);
  border-radius: 6px;
  background: var(--paper);
  color: var(--a);
  font-family: var(--font-mono);
  font-size: 0.88em;
}

.table-scroll {
  max-width: 100%;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  margin: 0.85em 0;
  border: 1px solid var(--edge);
  border-radius: var(--radius-sm);
  background: var(--paper);
}

table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

th,
td {
  padding: 9px 13px;
  border-bottom: 1px solid var(--rule);
  white-space: nowrap;
  vertical-align: middle;
}

th {
  background: var(--wash);
  color: var(--mut);
  font-size: 12px;
  font-weight: 680;
}

td {
  color: var(--ink);
}

tbody tr:last-child td {
  border-bottom: 0;
}

tbody tr:hover td {
  background: color-mix(in srgb, var(--soft) 55%, transparent);
}

@media (max-width: 768px) {
  .message-content {
    font-size: 14px;
    line-height: 1.72;
  }

  th,
  td {
    padding: 8px 10px;
    font-size: 12.5px;
  }
}
</style>

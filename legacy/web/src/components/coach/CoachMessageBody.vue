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
import type { TermAnnotation } from "../../../../mobile/utils/coachPresentation";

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
  color: var(--gl-text-primary);
  font-size: 14px;
  line-height: 1.75;
}

.body-paragraph {
  margin: 0 0 0.75em;
  white-space: pre-wrap;
}

.message-content > :last-child {
  margin-bottom: 0;
}

.body-heading {
  margin: 1em 0 0.5em;
  color: var(--gl-text-primary);
  font-weight: 700;
  line-height: 1.35;
  letter-spacing: -0.015em;
}

.message-content > .body-heading:first-child {
  margin-top: 0;
}

.heading-l1,
.heading-l2 {
  font-size: 16px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--gl-border-subtle);
}

.heading-l3 {
  font-size: 14.5px;
  color: var(--gl-brand-strong);
}

.heading-l4 {
  font-size: 13.5px;
  color: var(--gl-text-secondary);
}

.body-list {
  margin: 0.45em 0 0.8em;
  padding-left: 1.35em;
  display: grid;
  gap: 0.42em;
}

.body-list li {
  color: var(--gl-text-primary);
}

.body-list li::marker {
  color: var(--gl-primary);
  font-weight: 700;
}

.body-quote {
  margin: 0.7em 0;
  padding: 10px 14px;
  border-left: 3px solid var(--gl-primary);
  border-radius: 0 var(--gl-radius-sm) var(--gl-radius-sm) 0;
  background: var(--gl-bg-subtle);
  color: var(--gl-text-secondary);
  font-size: 13.5px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.body-code {
  margin: 0.7em 0;
  padding: 12px 14px;
  overflow-x: auto;
  border: 1px solid var(--gl-border-subtle);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
  color: var(--gl-text-primary);
  font-family: var(--gl-font-mono);
  font-size: 12.5px;
  line-height: 1.6;
}

.inline-code {
  padding: 1px 5px;
  border: 1px solid var(--gl-border-subtle);
  border-radius: 4px;
  background: var(--gl-bg-muted);
  color: var(--gl-brand-strong);
  font-family: var(--gl-font-mono);
  font-size: 0.9em;
}

.table-scroll {
  max-width: 100%;
  overflow-x: auto;
  margin: 0.75em 0;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-sm);
}

table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  white-space: nowrap;
  font-size: 13px;
}

th,
td {
  padding: 8px 12px;
  border-bottom: 1px solid var(--gl-border-subtle);
}

th {
  background: var(--gl-bg-subtle);
  color: var(--gl-text-secondary);
  font-size: 12px;
  font-weight: 650;
}

tbody tr:last-child td {
  border-bottom: 0;
}

tbody tr:hover td {
  background: var(--gl-bg-hover);
}
</style>

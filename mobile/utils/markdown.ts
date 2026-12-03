export interface MarkdownBlock { kind: 'heading' | 'paragraph' | 'code' | 'list' | 'quote' | 'table'; text: string; rows?: string[][] }
function cells(line: string): string[] {
  return line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim().replace(/\*\*(.*?)\*\*/g, '$1'))
}
/** Plain text blocks only: no HTML, image loading, scripts or unsafe links. */
export function markdownBlocks(text: string): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = []; let code = false;
  const lines = text.slice(0, 60000).split(/\r?\n/)
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index]
    if (line.trim().startsWith('```')) { code = !code; continue; }
    if (!code && !line.trim()) continue
    if (!code && line.includes('|') && lines[index + 1]?.includes('|')) {
      const header = cells(line)
      const rule = cells(lines[index + 1])
      if (header.length >= 2 && header.length === rule.length && rule.every(cell => /^:?-{3,}:?$/.test(cell))) {
        const rows = [header]; index++
        while (lines[index + 1]?.includes('|') && cells(lines[index + 1]).length === header.length) rows.push(cells(lines[++index]))
        blocks.push({ kind: 'table', text: '', rows }); continue
      }
    }
    blocks.push({ kind: code ? 'code' : /^#{1,6}\s/.test(line) ? 'heading' : /^\s*([-*]|\d+[.)])\s/.test(line) ? 'list' : /^\s*>\s?/.test(line) ? 'quote' : 'paragraph',
      text: code ? line : line.replace(/^#{1,6}\s+/, '').replace(/^\s*[-*]\s+/, '• ').replace(/^\s*>\s?/, '').replace(/\*\*(.*?)\*\*/g, '$1') });
  }
  return blocks;
}

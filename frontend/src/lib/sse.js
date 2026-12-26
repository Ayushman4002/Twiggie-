// Fetch-based SSE parser. Handles split records, CRLF and multi-line data fields.
export function createSSEParser(onEvent) {
  let buffer = '';
  const dispatch = (record) => {
    const parts = record.split(/\r?\n/).filter(line => line.startsWith('data:'))
      .map(line => line.slice(5).replace(/^ /, ''));
    if (!parts.length) return;
    const payload = parts.join('\n');
    if (payload === '[DONE]') return;
    onEvent(JSON.parse(payload));
  };
  return {
    push(chunk) {
      buffer += chunk;
      let match;
      while ((match = /\r?\n\r?\n/.exec(buffer))) {
        const record = buffer.slice(0, match.index);
        buffer = buffer.slice(match.index + match[0].length);
        dispatch(record);
      }
    },
    finish() {
      if (buffer.trim()) dispatch(buffer);
      buffer = '';
    },
  };
}

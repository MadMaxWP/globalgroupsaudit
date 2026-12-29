import { onMounted, ref } from 'vue';

export async function get(path, method = 'GET') {
  let response, data;
  try {
    response = await fetch('/api/' + path, { method });
    data = await response.json();
  } catch (e) {
    throw new Error('The tool did not answer. Please try again in a moment.');
  }
  if (!response.ok) throw Object.assign(new Error(data.error || 'Request failed.'), { status: response.status });
  return data;
}

// for pages: what they show, or why they can't
export function useData(path) {
  const data = ref(null), error = ref(null);
  onMounted(async () => {
    try { data.value = await get(path); } catch (e) { error.value = e; }
  });
  return { data, error };
}

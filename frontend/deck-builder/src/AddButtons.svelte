<!-- "+ Main" / "+ Side" for one search result (checklist 3.3, 3.4, 3.7). -->
<script lang="ts">
    let {
        name,
        busy,
        onadd,
    }: { name: string; busy: boolean; onadd: (name: string, isSideboard: boolean) => void } =
        $props();
</script>

<div class="mc-db-result-acts">
    <button
        type="button"
        class="mc-tag-btn"
        aria-label={`Add ${name} to the main deck`}
        disabled={busy}
        onclick={() => onadd(name, false)}>+ Main</button
    >
    <button
        type="button"
        class="mc-tag-btn"
        aria-label={`Add ${name} to the sideboard`}
        disabled={busy}
        onclick={() => onadd(name, true)}>+ Side</button
    >
</div>

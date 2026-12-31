<!-- The deck name with inline rename (checklist 5.1): click, Enter or Space starts it
     (a real button inside the heading);
     Enter or leaving the field keeps the new name, Escape cancels. An empty or unchanged
     name keeps the old one. -->
<script lang="ts">
    let {
        name,
        disabled,
        onrename,
    }: { name: string; disabled: boolean; onrename: (name: string) => void } = $props();

    let editing = $state(false);
    let draft = $state('');

    function start(): void {
        if (disabled || editing) return;
        draft = name;
        editing = true;
    }

    function finish(keep: boolean): void {
        if (!editing) return;
        editing = false;
        const next = draft.trim();
        if (keep && next !== '' && next !== name) onrename(next);
    }

    function onkeydown(event: KeyboardEvent): void {
        if (event.key === 'Enter') {
            event.preventDefault();
            finish(true);
        } else if (event.key === 'Escape') {
            event.preventDefault();
            finish(false);
        }
    }

    function focusAndSelect(input: HTMLInputElement): void {
        input.focus();
        input.select();
    }
</script>

{#if editing}
    <input
        class="mc-db-title mc-db-title-input"
        type="text"
        aria-label="Deck name"
        maxlength="200"
        bind:value={draft}
        {onkeydown}
        onblur={() => finish(true)}
        {@attach focusAndSelect}
    />
{:else}
    <h1 class="mc-db-title">
        <button type="button" class="title-button" title="Click to rename" {disabled} onclick={start}
            >{name}</button
        >
    </h1>
{/if}

<style>
    .title-button {
        all: unset;
        cursor: text;
    }

    .title-button:focus-visible {
        outline: 2px solid currentColor;
        outline-offset: 2px;
    }
</style>

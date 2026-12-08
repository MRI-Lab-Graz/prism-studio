/** `--where` picks on the Recipes page: chips are stored as `column=value`; the CLI term syntax is built here.
 *  Values of one column are alternatives (`col=a,b`), different columns all have to hold (one term each). */
const split = (entry) => {
    const at = entry.indexOf('=');
    return [entry.slice(0, at), entry.slice(at + 1)];
};

export function whereTerms(entries) {
    const byColumn = new Map();
    for (const entry of entries) {
        const [column, value] = split(entry);
        byColumn.set(column, [...(byColumn.get(column) || []), value]);
    }
    return [...byColumn].map(([column, values]) => `${column}=${values.join(',')}`);
}

export const whereChipText = (entry) => split(entry).join(': ');

/** The "Subjects" picker (Recipes page, export): a column pull-down, then that column's values, and green chips.
 *  What is picked leaves the value list (it is a chip now); clicking a chip puts it back. `loadOptions()` resolves to
 *  `{column: [values]}` (the backend's `where_options`); `terms()` is what the run sends as `where`. */
export function mountWhereFilter({ columnSelect, valueSelect, chipsEl, loadOptions, mountChipArea }) {
    let options = {};
    let token = 0;
    const area = mountChipArea(chipsEl, { chipText: whereChipText, onChange: fillValues });

    function fillValues() {
        const column = columnSelect.value;
        const picked = area.getValues();
        valueSelect.innerHTML = '';
        valueSelect.appendChild(new Option('Pick a value', ''));
        (options[column] || [])
            .filter((value) => !picked.includes(`${column}=${value}`))
            .forEach((value) => valueSelect.appendChild(new Option(value, value)));
        valueSelect.disabled = !column;
    }

    function fillColumns() {
        columnSelect.innerHTML = '';
        columnSelect.appendChild(new Option('All subjects', ''));
        Object.keys(options).forEach((column) => columnSelect.appendChild(new Option(column, column)));
        columnSelect.disabled = Object.keys(options).length === 0;
        fillValues();
    }

    columnSelect.addEventListener('change', fillValues);
    valueSelect.addEventListener('change', () => {
        if (columnSelect.value && valueSelect.value) area.addValue(`${columnSelect.value}=${valueSelect.value}`);
    });

    return {
        terms: () => whereTerms(area.getValues()),
        /** Forget the picks and read the lists again (a project was opened or changed). */
        async refresh() {
            const mine = ++token;
            options = {};
            area.setValues([]);
            fillColumns();
            try {
                const loaded = await loadOptions();
                if (mine !== token) return;
                options = loaded || {};
                fillColumns();
            } catch (error) {
                console.error('Failed to load subject filter options:', error);
            }
        },
    };
}

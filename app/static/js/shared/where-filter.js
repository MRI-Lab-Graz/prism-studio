/** `--where` picks on the Recipes and export pages: chips are stored as `column=value` or `column<number` (also
 *  `<=`, `>`, `>=`); the CLI term syntax is built here. Values of one column are alternatives (`col=a,b`); comparisons
 *  and different columns all have to hold (one term each). */
const SIGNS = { '=': '=', '<': '<', '<=': '\u2264', '>': '>', '>=': '\u2265' };
const split = (entry) => entry.match(/^(.*?)(<=|>=|<|>|=)(.*)$/s).slice(1);

export function whereTerms(entries) {
    const terms = new Map();
    for (const entry of entries) {
        const [column, op, value] = split(entry);
        if (op !== '=') terms.set(entry, entry);
        else terms.set(column, terms.has(column) ? `${terms.get(column)},${value}` : entry);
    }
    return [...terms.values()];
}

export function whereChipText(entry, options = {}) {
    const [column, op, value] = split(entry);
    if (op !== '=') return `${column} ${SIGNS[op]} ${value}`;
    return `${column}: ${options[column]?.labels?.[value] ?? value}`;
}

/** The "Subjects" picker (Recipes page, export): a column pull-down, then either that column's values or, for a number
 *  column, an operator and a number; what is picked is a green chip (a picked value leaves the list; clicking the chip
 *  puts it back). `loadOptions()` resolves to the backend's `where_options`; `terms()` is what the run sends as `where`. */
export function mountWhereFilter({ columnSelect, valueSelect, chipsEl, loadOptions, mountChipArea }) {
    let options = {};
    let token = 0;
    const area = mountChipArea(chipsEl, { chipText: (entry) => whereChipText(entry, options), onChange: fillValues });

    // number columns: [operator][number][Add] in place of the value pull-down
    const small = valueSelect.classList.contains('form-select-sm');
    const compare = document.createElement('div');
    compare.className = `input-group d-none${small ? ' input-group-sm mt-1' : ''}`;
    const opSelect = document.createElement('select');
    opSelect.className = 'form-select flex-grow-0 w-auto';
    opSelect.setAttribute('aria-label', 'Comparison');
    Object.entries(SIGNS).forEach(([op, sign]) => opSelect.appendChild(new Option(sign, op)));
    const numberInput = document.createElement('input');
    numberInput.type = 'number';
    numberInput.step = 'any';
    numberInput.className = 'form-control';
    numberInput.setAttribute('aria-label', 'Number');
    const addButton = document.createElement('button');
    addButton.type = 'button';
    addButton.className = 'btn btn-outline-success';
    addButton.textContent = 'Add';
    compare.append(opSelect, numberInput, addButton);
    valueSelect.after(compare);

    function addComparison() {
        if (!columnSelect.value || numberInput.value === '') return;
        area.addValue(`${columnSelect.value}${opSelect.value}${numberInput.value}`);
        numberInput.value = '';
    }
    addButton.addEventListener('click', addComparison);
    numberInput.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        addComparison();
    });

    function fillValues() {
        const column = columnSelect.value;
        const option = options[column];
        const isNumber = option?.kind === 'number';
        compare.classList.toggle('d-none', !isNumber);
        valueSelect.classList.toggle('d-none', isNumber);
        numberInput.placeholder = isNumber ? `${option.min} to ${option.max}` : '';
        const picked = area.getValues();
        valueSelect.innerHTML = '';
        valueSelect.appendChild(new Option('Pick a value', ''));
        (option?.values || [])
            .filter((value) => !picked.includes(`${column}=${value}`))
            .forEach((value) => {
                const label = option.labels?.[value];
                valueSelect.appendChild(new Option(label ? `${value} \u00b7 ${label}` : value, value));
            });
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

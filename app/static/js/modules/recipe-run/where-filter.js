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

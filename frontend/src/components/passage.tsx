import type { Block } from "@/lib/types";

/** The content of a passage, with the units from `start` to `end` marked. */
export function PassageText({
  blocks,
  start = -1,
  end = -1,
}: {
  blocks: Block[];
  start?: number;
  end?: number;
}) {
  const offsets = blocks.map((_, index) =>
    blocks.slice(0, index).reduce((sum, block) => sum + block.units.length, 0),
  );
  return blocks.map((block, index) => {
    const offset = offsets[index]!;
    const marked = (unit: number) => offset + unit >= start && offset + unit < end;
    if (block.kind === "table") {
      return (
        <div key={index} className="my-4 overflow-x-auto font-sans text-base">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b-2 border-ink">
                {block.head.map((cell, column) => (
                  <th key={column} className="py-2 pr-5 font-semibold">
                    {cell}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, unit) => (
                <tr
                  key={unit}
                  data-marked={marked(unit) || undefined}
                  className={`border-b border-rule align-top ${marked(unit) ? "bg-marker" : ""}`}
                >
                  {row.map((cell, column) => (
                    <td key={column} className="py-2 pr-5 first:pl-1">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    const text = block.units.map((unit, number) => (
      <span key={number}>
        {marked(number) ? (
          <mark data-marked className="marked bg-transparent text-inherit">
            {unit}
          </mark>
        ) : (
          unit
        )}{" "}
      </span>
    ));
    return block.kind === "item" ? (
      <p key={index} className="my-2 pl-6 -indent-4 before:mr-2 before:content-['•']">
        {text}
      </p>
    ) : (
      <p key={index} className="my-3">
        {text}
      </p>
    );
  });
}

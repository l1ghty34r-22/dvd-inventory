import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import { CopyFields } from "../components/CopyFields";
import { TitleBody } from "../components/TitleInfo";
import { TitlePageLayout } from "../components/TitlePageLayout";
import { useBack } from "../router";

export const SHELF_PAGE = "/dashboard/collection";

/** A disc on your shelf, on its own page: your copy (format, where it is, condition), story, cast. */
export function DiscPage({ itemId }: { itemId: number }) {
  const back = useBack(SHELF_PAGE);
  const query = useQuery({
    queryKey: ["inventory", "item", itemId],
    queryFn: () => api.getItem(itemId),
    retry: false,
  });
  const item = query.data?.item;
  const details = query.data?.details ?? null;

  return (
    <TitlePageLayout
      backLabel="Back to my collection"
      onBack={back}
      status={
        query.isError ? (
          <p className="error">
            This disc isn't on your shelf any more.
          </p>
        ) : (
          <p className="muted">Loading…</p>
        )
      }
      title={item?.movie}
      details={details}
      format={item?.format}
      panel={
        item && (
          <div className="title-panel wide">
            <h2>Your copy</h2>
            {/* Removing it goes back to the shelf. */}
            <CopyFields item={item} onRemoved={back} />
            {item.notes && <p className="muted">{item.notes}</p>}
          </div>
        )
      }
    >
      {query.data?.details_error && <p className="muted">{query.data.details_error}</p>}
      {query.data && !details && !query.data.details_error && (
        <p className="muted">
          This title was added by hand, so there is no description or cast for it.
        </p>
      )}
      {details && <TitleBody details={details} />}
    </TitlePageLayout>
  );
}

import { Page, PageHeader, Panel } from "@/components/page";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";

/** For the judges. It is filled in when the project is final. */
export function Presentation() {
  return (
    <Page>
      <PageHeader title="Presentation" />
      <Panel className="flex-1">
        <Empty>
          <EmptyHeader>
            <EmptyTitle>The presentation comes here</EmptyTitle>
            <EmptyDescription>
              Our vision, the scope, the architecture and the team behind Vehicle Watch.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      </Panel>
    </Page>
  );
}

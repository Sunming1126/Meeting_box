"""Compile a small model proposal into server-owned IDs and evidence anchors."""
from .guards import bind_evidence, require, validate_ledger


def assemble_ledger(snapshot, proposal):
    segments = {s['segmentId']: s for s in snapshot['segments']}
    evidence, anchors, local_ids, facts = [], {}, {}, []

    def bind(quotes):
        result = []
        for row in quotes:
            require(row['segmentId'] in segments, 'Unknown source segment')
            bound = bind_evidence(segments[row['segmentId']], row['quote'], 'pending', char_start=row.get('charStart'))
            key = (bound['segmentId'], bound['charStart'], bound['charEnd'])
            if key not in anchors:
                ident = f'E{len(evidence)+1:04d}'
                bound['evidenceId'] = ident
                anchors[key] = ident
                evidence.append(bound)
            if anchors[key] not in result:
                result.append(anchors[key])
        return result

    for row in proposal['facts']:
        require(row['localId'] not in local_ids, 'Duplicate local fact ID')
        ident = f'F{len(facts)+1:04d}'
        local_ids[row['localId']] = ident
        fact = {k:row[k] for k in ('kind','state','text','owner','proposedBy','dueRaw','qualifiers')}
        fact.update(factId=ident,evidenceIds=bind(row['evidence']))
        facts.append(fact)
    relations = []
    for row in proposal['relations']:
        require(row['fromLocalId'] in local_ids and row['toLocalId'] in local_ids, 'Unknown local relation')
        relations.append(dict(type=row['type'],fromFactId=local_ids[row['fromLocalId']],
                              toFactId=local_ids[row['toLocalId']],evidenceIds=bind(row['evidence'])))
    result = dict(schemaVersion='1.0',snapshotId=snapshot['snapshotId'],sourceHash=snapshot['sourceHash'],
                  facts=facts,evidence=evidence,relations=relations)
    validate_ledger(snapshot,result)
    return result

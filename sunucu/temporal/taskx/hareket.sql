-- TaskX already displays these titles. Exclude issue bodies, comments and user fields.
WITH tasks AS (
    SELECT i.id,
        i.name AS title, i.completed_at AS completed,
        coalesce((
            SELECT l.name FROM issue_labels il
            JOIN labels l ON l.id = il.label_id AND l.project_id = i.project_id
            WHERE il.issue_id = i.id AND il.deleted_at IS NULL AND l.deleted_at IS NULL
              AND l.name IN ('poc','mvp','post-mvp','scale','enterprise')
            ORDER BY il.created_at DESC, il.id DESC LIMIT 1
        ), '') AS stage,
        CASE p.identifier WHEN 'IDP' THEN 'ID' ELSE p.identifier END AS prefix,
        i.external_id, i.external_source, i.sequence_id, i.archived_at IS NOT NULL AS archived,
        s.name AS status, i.created_at::date AS created, i.completed_at::date AS finished
    FROM issues i
    JOIN projects p ON p.id = i.project_id
    JOIN workspaces w ON w.id = i.workspace_id AND w.id = p.workspace_id
    JOIN states s ON s.id = i.state_id AND s.project_id = i.project_id
    WHERE w.slug = 'agentix' AND p.identifier IN ('CC', 'CW', 'IDP')
        AND i.deleted_at IS NULL AND p.deleted_at IS NULL AND NOT i.is_draft
), scope AS (
    SELECT *,
        CASE WHEN coalesce(external_id, '') = '' OR external_source = 'idpass-release'
            THEN prefix || '-P' || sequence_id ELSE external_id END AS code
    FROM tasks
    WHERE coalesce(external_id, '') = '' OR external_id LIKE prefix || '-%'
        OR (prefix = 'ID' AND external_source = 'idpass-release' AND external_id ~ '^IP-[BUPSEF][0-9]+$')
)
SELECT json_build_object('an', statement_timestamp(), 'isler', json_agg(json_build_object(
    'baslik', title, 'asama', stage, 'bitis_ani', completed,
    'kimlik', code, 'eklenen', created, 'bitti', finished, 'arsiv', archived,
    'ilk', coalesce(first_state, status), 'durum', status, 'gecis', coalesce(transitions, '[]'),
    'yayin', CASE WHEN external_source = 'idpass-release' THEN external_id ELSE '' END
) ORDER BY code))
FROM scope t
CROSS JOIN LATERAL (
    SELECT (array_agg(a.old_value ORDER BY a.created_at, a.id))[1] AS first_state,
        json_agg(json_build_array(a.created_at::date, a.new_value)
            ORDER BY a.created_at, a.id) AS transitions
    FROM issue_activities a
    WHERE a.issue_id = t.id AND a.field = 'state' AND a.deleted_at IS NULL
) c;

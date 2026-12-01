{# 取り込んだ GeoPackage を取得した記録。pipelines/vegetation.py が data/vegetation/source_file.ndjson に書いたものをそのまま読む。 #}

select *
from read_json(
    'data/vegetation/source_file.ndjson',
    format = 'newline_delimited',
    columns = {
        file: 'VARCHAR',
        url: 'VARCHAR',
        sha256: 'VARCHAR',
        bytes: 'BIGINT',
        media_type: 'VARCHAR',
        retrieved_at: 'VARCHAR',
        etag: 'VARCHAR',
        last_modified: 'VARCHAR',
        title: 'VARCHAR',
        description: 'VARCHAR',
        resource_modified: 'VARCHAR'
    }
)

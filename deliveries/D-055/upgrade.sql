BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE kb_embedding(
 chunk_id bigint NOT NULL REFERENCES kb_chunk ON DELETE CASCADE,
 encoder_id varchar(64) NOT NULL, model_name varchar(128) NOT NULL,
 embedding vector(1024) NOT NULL CHECK(vector_norm(embedding)>0),
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(chunk_id,encoder_id));
CREATE INDEX kb_embedding_cos ON kb_embedding USING hnsw(embedding vector_cosine_ops) WITH(m=16,ef_construction=96);
CREATE INDEX kb_embedding_encoder ON kb_embedding(encoder_id,chunk_id);
CREATE TABLE kb_terms(
 chunk_id bigint NOT NULL REFERENCES kb_chunk ON DELETE CASCADE,
 term text NOT NULL, tf int NOT NULL, PRIMARY KEY(term,chunk_id));
CREATE INDEX kb_terms_chunk ON kb_terms(chunk_id);
CREATE TABLE kb_lengths(chunk_id bigint PRIMARY KEY REFERENCES kb_chunk ON DELETE CASCADE, dl integer NOT NULL);
CREATE FUNCTION kb_words(s text) RETURNS SETOF text LANGUAGE sql IMMUTABLE STRICT AS $$
 WITH words AS (SELECT m[1] word FROM regexp_matches(lower(s),'([a-z0-9_-]+|[㐀-鿿]+)','g') m)
 SELECT left(word,128) FROM words WHERE word ~ '^[a-z0-9_-]' OR char_length(word)=1
 UNION ALL SELECT substr(word,i,2) FROM words CROSS JOIN LATERAL generate_series(1,char_length(word)-1) i
 WHERE word !~ '^[a-z0-9_-]'
$$;
CREATE FUNCTION kb_update_terms() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='UPDATE' THEN
   IF OLD.content IS NOT DISTINCT FROM NEW.content AND OLD.section_path IS NOT DISTINCT FROM NEW.section_path
       AND OLD.title=NEW.title THEN RETURN NEW; END IF;
   DELETE FROM kb_terms WHERE chunk_id=NEW.chunk_id;
   DELETE FROM kb_embedding WHERE chunk_id=NEW.chunk_id;
 END IF;
 INSERT INTO kb_terms SELECT NEW.chunk_id,word,count(*) FROM kb_words(concat_ws(' ',NEW.title,NEW.section_path,NEW.content)) word GROUP BY word;
 INSERT INTO kb_lengths SELECT NEW.chunk_id,coalesce(sum(tf),0) FROM kb_terms WHERE chunk_id=NEW.chunk_id
 ON CONFLICT(chunk_id) DO UPDATE SET dl=excluded.dl;
 RETURN NEW;
END $$;
LOCK TABLE kb_chunk IN SHARE ROW EXCLUSIVE MODE;
INSERT INTO kb_terms SELECT c.chunk_id,word,count(*) FROM kb_chunk c
 CROSS JOIN LATERAL kb_words(concat_ws(' ',c.title,c.section_path,c.content)) word GROUP BY c.chunk_id,word;
INSERT INTO kb_lengths SELECT c.chunk_id,coalesce(sum(t.tf),0) FROM kb_chunk c LEFT JOIN kb_terms t USING(chunk_id) GROUP BY c.chunk_id;
CREATE TRIGGER kb_lexical AFTER INSERT OR UPDATE OF content,section_path,title ON kb_chunk
 FOR EACH ROW EXECUTE FUNCTION kb_update_terms();
CREATE INDEX kb_active_versions ON kb_version(tenant,warehouse,base_id,title,rev) WHERE state='live';
CREATE INDEX kb_parent ON kb_chunk(tenant,warehouse,base_id,title,rev,parent_no,seq) WHERE enabled;
GRANT SELECT,INSERT,DELETE ON kb_embedding,kb_terms TO wms_kb_app;
GRANT SELECT,INSERT,UPDATE ON kb_lengths TO wms_kb_app;
COMMIT;

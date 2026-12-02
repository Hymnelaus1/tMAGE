# Sürüm yedekleri

Kod, prompt, RAG verisi veya çalışma ayarlarını değiştiren her sürüm için ilk düzenlemeden önce `scripts/backup_version.sh <surum>-once` çalıştır. Değişiklikler test edildikten sonra `scripts/backup_version.sh <surum>-sonra` çalıştır. Etikette sürüm numarasını veya kısa bir değişiklik adını kullan. Başarısız bir yedeği tamamlanmış olarak bildirme.

Komut, yerel ayarlar ve commit edilmemiş kaynaklar dahil sürüm dosyalarını kullanıcının özel `~/tmage-version-backups/` klasörüne yazar ve SHA-256 doğrulaması yapar. Tam koşu geçmişi için mevcut zamanlanmış yedekleme kullanılır.

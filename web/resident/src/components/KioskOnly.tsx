// Kiosk-only mode (owner 2026-12-09, setting chat_access.kiosk_only): a browser that is not a KortexD kiosk (and not
// signed-in portal staff) sees where AMIGO is available instead of the chat. No microphone, no requests.
const TEXT: [string, string, string, 'rtl' | 'ltr'][] = [
  ['he', 'אמיגו נתניה', 'העוזרת למיצוי זכויות לעולים חדשים זמינה בעמדות המידע של עיריית נתניה. לבירור זכויות אפשר לפנות לאגף הקליטה: 09-9678142.', 'rtl'],
  ['en', 'AMIGO Netanya', "The rights assistant for new immigrants is available at the Netanya municipality's information kiosks. For questions about your rights, call the Klita department: 09-9678142.", 'ltr'],
  ['fr', 'AMIGO Netanya', "L'assistante des droits des nouveaux immigrants est disponible aux bornes d'information de la mairie de Netanya. Pour vos droits, appelez le département Klita : 09-9678142.", 'ltr'],
  ['es', 'AMIGO Netanya', 'La asistente de derechos para nuevos inmigrantes está disponible en los quioscos de información de la municipalidad de Netanya. Para consultas, llame al departamento Klita: 09-9678142.', 'ltr'],
  ['ru', 'AMIGO Нетания', 'Помощница по правам новых репатриантов доступна в информационных киосках муниципалитета Нетании. По вопросам прав звоните в отдел абсорбции: 09-9678142.', 'ltr'],
  ['am', 'አሚጎ ናታንያ', 'ለአዲስ ስደተኞች የመብቶች ረዳት በናታንያ ማዘጋጃ ቤት የመረጃ ኪዮስኮች ይገኛል። ስለ መብቶችዎ ለመጠየቅ የክሊታ ክፍልን ይደውሉ፦ 09-9678142።', 'ltr'],
];

export function KioskOnly() {
  return (
    <main className="view kiosk-only" style={{ maxWidth: 640, margin: '0 auto', padding: '32px 16px' }}>
      {TEXT.map(([lang, title, body, dir]) => (
        <section key={lang} lang={lang} dir={dir} style={{ marginBottom: 22 }}>
          <h2 style={{ margin: '0 0 6px', fontSize: '1.15rem' }}>{title}</h2>
          <p style={{ margin: 0, lineHeight: 1.6 }}>{body}</p>
        </section>
      ))}
    </main>
  );
}

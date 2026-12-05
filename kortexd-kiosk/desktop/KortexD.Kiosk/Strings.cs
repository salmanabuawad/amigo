namespace KortexD.Kiosk;

/// <summary>Public screens in the six languages (shown together: nobody has chosen a language yet).
/// No technical detail is ever shown to visitors.</summary>
internal static class Strings
{
    public static readonly (string Lang, bool Rtl)[] Languages =
        [("he", true), ("en", false), ("ru", false), ("am", false), ("fr", false), ("es", false)];

    public static readonly Dictionary<string, Dictionary<string, string>> Text = new()
    {
        ["unavailable"] = new()
        {
            ["he"] = "השירות אינו זמין כרגע. מתחברים מחדש…",
            ["en"] = "The service is temporarily unavailable. Reconnecting…",
            ["ru"] = "Сервис временно недоступен. Переподключаемся…",
            ["am"] = "አገልግሎቱ ለጊዜው አይገኝም። እንደገና በመገናኘት ላይ…",
            ["fr"] = "Le service est momentanément indisponible. Reconnexion…",
            ["es"] = "El servicio no está disponible en este momento. Reconectando…",
        },
        ["maintenance"] = new()
        {
            ["he"] = "העמדה בתחזוקה. נחזור בקרוב.",
            ["en"] = "This station is under maintenance. We will be back shortly.",
            ["ru"] = "Станция на техническом обслуживании. Скоро вернёмся.",
            ["am"] = "ጣቢያው በጥገና ላይ ነው። በቅርቡ እንመለሳለን።",
            ["fr"] = "Cette borne est en maintenance. Nous revenons bientôt.",
            ["es"] = "Esta estación está en mantenimiento. Volvemos pronto.",
        },
        ["closed"] = new()
        {
            ["he"] = "העמדה סגורה כעת. שעות הפעילות: {0}",
            ["en"] = "This station is closed now. Opening hours: {0}",
            ["ru"] = "Станция сейчас закрыта. Часы работы: {0}",
            ["am"] = "ጣቢያው አሁን ዝግ ነው። የሥራ ሰዓት፦ {0}",
            ["fr"] = "Cette borne est fermée. Horaires : {0}",
            ["es"] = "Esta estación está cerrada. Horario: {0}",
        },
        ["disabled"] = new()
        {
            ["he"] = "העמדה אינה פעילה כרגע.",
            ["en"] = "This station is out of service.",
            ["ru"] = "Станция временно не работает.",
            ["am"] = "ጣቢያው አሁን አገልግሎት አይሰጥም።",
            ["fr"] = "Cette borne est hors service.",
            ["es"] = "Esta estación está fuera de servicio.",
        },
        ["starting"] = new()
        {
            ["he"] = "מתחילים…", ["en"] = "Starting…", ["ru"] = "Запуск…", ["am"] = "በመጀመር ላይ…",
            ["fr"] = "Démarrage…", ["es"] = "Iniciando…",
        },
        ["updating"] = new()
        {
            ["he"] = "מעדכנים את העמדה. רק רגע…", ["en"] = "Updating this station. One moment…",
            ["ru"] = "Обновление станции. Минуту…", ["am"] = "ጣቢያውን በማዘመን ላይ። ትንሽ ይጠብቁ…",
            ["fr"] = "Mise à jour de la borne. Un instant…", ["es"] = "Actualizando la estación. Un momento…",
        },
    };
}

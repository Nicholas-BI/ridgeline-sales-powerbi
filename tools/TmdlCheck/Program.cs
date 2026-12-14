// TmdlCheck: loads the semantic model with Microsoft's own TMDL reader (Microsoft.AnalysisServices),
// lists tables, relationships and roles, flags measures with no description and runs Model.Validate().
// Usage: dotnet run --project tools/TmdlCheck -- RidgelineSales.SemanticModel/definition [roundtrip-output-folder]

using System;
using System.Linq;
using Microsoft.AnalysisServices.Tabular;
using Microsoft.AnalysisServices.Tabular.Tmdl;

class P {
  static int Main(string[] a) {
    try {
      var db = TmdlSerializer.DeserializeDatabaseFromFolder(a[0]);
      var m = db.Model;
      Console.WriteLine($"Database '{db.Name}' compat {db.CompatibilityLevel}");
      foreach (var t in m.Tables)
        Console.WriteLine($"  table {t.Name}: {t.Columns.Count(c=>c.Type!=ColumnType.RowNumber)} cols, {t.Measures.Count} measures, {t.Partitions.Count} partitions, dataCategory={t.DataCategory}");
      foreach (SingleColumnRelationship r in m.Relationships)
        Console.WriteLine($"  rel {r.FromTable.Name}[{r.FromColumn.Name}] -> {r.ToTable.Name}[{r.ToColumn.Name}] active={r.IsActive} {r.CrossFilteringBehavior}");
      foreach (var r in m.Roles)
        Console.WriteLine($"  role {r.Name}: " + string.Join("; ", r.TablePermissions.Select(tp => tp.Table.Name + " => " + tp.FilterExpression)));
      foreach (var e in m.Expressions) Console.WriteLine($"  expression {e.Name}");
      var missingDesc = m.Tables.SelectMany(t=>t.Measures).Where(x=>string.IsNullOrWhiteSpace(x.Description)).Select(x=>x.Name).ToList();
      Console.WriteLine($"  measures without description: {missingDesc.Count} {string.Join(", ", missingDesc)}");
      try { var v = m.Validate(); Console.WriteLine($"  Validate(): {v.Errors.Count} errors"); foreach (var e in v.Errors) Console.WriteLine("    " + e.Message); }
      catch (Exception ex) { Console.WriteLine("  Validate() unavailable: " + ex.GetType().Name + " " + ex.Message); }
      if (a.Length > 1) { TmdlSerializer.SerializeDatabaseToFolder(db, a[1]); Console.WriteLine("  round-trip written to " + a[1]); }
      return 0;
    } catch (Exception ex) { Console.WriteLine("FAILED: " + ex); return 1; }
  }
}

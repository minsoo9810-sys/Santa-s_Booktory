// 서재 또는 책방. 상단은 읽고 싶은 책들이 보관된 선반, 하단은 독서록 갤러리
import { Gallery } from '../components/Gallery';
import { WishShelf } from '../components/WishShelf';

export function ShelfPage({ entries, books, selectedId, selectBook, removeBook, writeAbout }) {
    return (<><div className="inner shelf-page">
        <div>
            <h1>서재</h1>
        </div>
        <WishShelf books={books} selectedId={selectedId} selectBook={selectBook} removeBook={removeBook} writeAbout={writeAbout}/>
        <Gallery entries={entries}/>
        </div></>) 
}